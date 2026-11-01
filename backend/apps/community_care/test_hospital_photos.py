"""Temporary geometric bitmap fixtures only. Never supplies production hospital photographs."""
from copy import deepcopy
from datetime import datetime,timezone
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.core.cache import cache
from django.core.management import call_command,CommandError
from django.test import SimpleTestCase,override_settings
from PIL import Image
from . import hospital_photos as photos


class HospitalPhotoTests(SimpleTestCase):
    def setUp(self):
        self.temp=TemporaryDirectory();self.root=Path(self.temp.name)
        self.settings=override_settings(HOSPITAL_PHOTO_ROOT=self.root,HOSPITAL_LOCAL_PHOTOS_ENABLED=True)
        self.settings.enable();cache.clear()
        (self.root/'fixture').mkdir()
        self.path=self.root/'fixture/node_90000001.jpg'
        Image.new('RGB',(640,400),(15,90,45)).save(self.path,'JPEG')
        self.entry={'osm_type':'node','osm_id':90000001,'relative_file':'fixture/node_90000001.jpg',
            'facility_name':'Isolated bitmap fixture','source_photographer':'Synthetic test bitmap',
            'copyright_owner':'Synthetic test','rights_basis':'LICENSE','license_name':'CC BY 4.0',
            'license_url':'https://creativecommons.org/licenses/by/4.0/','permission_reference':'',
            'attribution_text':'Synthetic test bitmap, CC BY 4.0',
            'review':{'status':'APPROVED','reviewed_by':'Isolated test reviewer','reviewed_at':datetime.now(timezone.utc).isoformat(),
                      'identity_confirmed':True,'rights_confirmed':True,'approved_osm_identity':'osm:node:90000001',
                      'approved_file_sha256':sha256(self.path.read_bytes()).hexdigest()}}
        self.write()

    def tearDown(self):
        self.settings.disable();self.temp.cleanup()

    def write(self,entries=None):
        (self.root/'manifest.json').write_text(json.dumps({'schema_version':1,'photos':entries if entries is not None else [self.entry]}),encoding='utf-8')

    def public(self):
        return photos.approved_photos({'osm:node:90000001'}).get('osm:node:90000001')

    def test_approved_photo_metadata_has_controlled_identity_url_and_no_private_fields(self):
        metadata=self.public().public()
        self.assertEqual(metadata['osm_id'],90000001);self.assertEqual(metadata['approval_status'],'APPROVED')
        self.assertTrue(metadata['url'].startswith('/api/care/discovery/hospital-images/node/90000001/'))
        for private in ['relative_file','reviewed_by','permission_reference','source_photographer']:
            self.assertNotIn(private,metadata)
        self.assertNotIn(str(self.root),json.dumps(metadata))

    def test_identity_mapping_uses_type_and_id_not_names(self):
        data={'results':[{'place_id':'osm:node:90000001','name':'Same name'},
                         {'place_id':'osm:way:90000001','name':'Same name'},
                         {'place_id':'osm:node:90000002','name':'Same name'}]}
        result=photos.attach_local_photos(data)
        self.assertIsNotNone(result['results'][0]['local_photo'])
        self.assertIsNone(result['results'][1]['local_photo']);self.assertIsNone(result['results'][2]['local_photo'])
        self.assertNotIn('local_photo',data['results'][0])

    def test_missing_manifest_or_image_preserves_placeholder(self):
        self.path.unlink();self.assertIsNone(self.public())
        (self.root/'manifest.json').unlink();self.assertEqual(photos.approved_photos({'osm:node:90000001'}),{})

    def test_unapproved_image_and_disabled_feature_are_never_exposed(self):
        url=self.public().public()['url']
        for status in ['DRAFT','PENDING','REJECTED']:
            self.entry['review']['status']=status;self.write()
            self.assertIsNone(self.public());self.assertEqual(self.client.get(url).status_code,404)
        self.entry['review']['status']='APPROVED';self.write()
        with override_settings(HOSPITAL_LOCAL_PHOTOS_ENABLED=False):
            self.assertIsNone(self.public());self.assertEqual(self.client.get(url).status_code,404)

    def test_missing_rights_and_mismatched_license_reject_approval(self):
        for field in ['source_photographer','copyright_owner','attribution_text','license_name','license_url']:
            entry=deepcopy(self.entry);entry[field]=''
            self.assertFalse(photos.check_photo(entry).approved,field)
        entry=deepcopy(self.entry);entry['license_url']='https://creativecommons.org/licenses/by-nc/4.0/'
        self.assertFalse(photos.check_photo(entry).approved)

    def test_permission_requires_documented_reference_and_public_credit(self):
        self.entry.update(rights_basis='PERMISSION',license_name='Used with permission',license_url='',permission_reference='')
        self.assertFalse(photos.check_photo(self.entry).approved)
        self.entry['permission_reference']='Retained written consent: isolated fixture only'
        self.assertTrue(photos.check_photo(self.entry).approved)

    def test_review_requires_identity_rights_date_actor_and_exact_file_hash(self):
        for field,value in [('identity_confirmed',False),('rights_confirmed','true'),('reviewed_by',''),
                            ('reviewed_at',''),('reviewed_at','2999-01-01T00:00:00+00:00'),('approved_file_sha256','0'*64)]:
            entry=deepcopy(self.entry);entry['review'][field]=value
            self.assertFalse(photos.check_photo(entry).approved,field)

    def test_modified_file_invalidates_approval_even_with_decoded_content_cached(self):
        url=self.public().public()['url'];self.assertEqual(self.client.get(url).status_code,200)
        Image.new('RGB',(640,400),(90,30,40)).save(self.path,'JPEG')
        self.assertIsNone(self.public());self.assertEqual(self.client.get(url).status_code,404)

    def test_reassigning_identical_bytes_to_another_osm_record_invalidates_prior_review(self):
        self.entry['osm_id']=90000002;self.entry['relative_file']='fixture/node_90000002.jpg'
        (self.root/'fixture/node_90000002.jpg').write_bytes(self.path.read_bytes())
        self.assertIn('APPROVAL_IDENTITY_MISMATCH',photos.check_photo(self.entry).errors)

    def test_format_and_extension_are_checked_from_content(self):
        for data in [b'not an image',b'<svg xmlns="http://www.w3.org/2000/svg"/>']:
            self.path.write_bytes(data);self.entry['review']['approved_file_sha256']=sha256(data).hexdigest()
            self.assertFalse(photos.check_photo(self.entry).approved)
        Image.new('RGB',(640,400)).save(self.path,'GIF')
        self.entry['review']['approved_file_sha256']=sha256(self.path.read_bytes()).hexdigest()
        self.assertIn('INVALID_IMAGE_FORMAT',photos.check_photo(self.entry).errors)
        Image.new('RGB',(640,400)).save(self.path,'PNG')
        self.entry['review']['approved_file_sha256']=sha256(self.path.read_bytes()).hexdigest()
        self.assertIn('EXTENSION_CONTENT_MISMATCH',photos.check_photo(self.entry).errors)

    def test_jpeg_png_webp_single_frame_content_is_supported(self):
        for fmt,ext,mime in [('JPEG','jpg','image/jpeg'),('PNG','png','image/png'),('WEBP','webp','image/webp')]:
            entry=deepcopy(self.entry);path=self.root/f'fixture/node_90000001.{ext}'
            Image.new('RGB',(640,400),(20,30,40)).save(path,fmt)
            entry['relative_file']=f'fixture/node_90000001.{ext}';entry['review']['approved_file_sha256']=sha256(path.read_bytes()).hexdigest()
            checked=photos.check_photo(entry);self.assertTrue(checked.approved,checked.errors);self.assertEqual(checked.image.mime,mime)

    def test_file_size_and_dimensions_are_bounded(self):
        Image.new('RGB',(319,200)).save(self.path,'JPEG')
        self.entry['review']['approved_file_sha256']=sha256(self.path.read_bytes()).hexdigest()
        self.assertIn('INVALID_IMAGE_DIMENSIONS',photos.check_photo(self.entry).errors)
        self.path.write_bytes(b'x'*(photos.MAX_BYTES+1))
        self.assertIn('IMAGE_TOO_LARGE',photos.check_photo(self.entry).errors)

    def test_traversal_urls_wrong_identity_and_windows_paths_are_rejected(self):
        for path in ['../outside.jpg','fixture/../../outside.jpg','C:/outside.jpg','fixture\\node_90000001.jpg',
                     'https://example.test/file.jpg','fixture/node_90000002.jpg','fixture/%2e%2e/node_90000001.jpg']:
            entry=deepcopy(self.entry);entry['relative_file']=path
            self.assertIn('UNSAFE_IMAGE_PATH',photos.check_photo(entry).errors,path)
        with patch.object(Path,'is_junction',return_value=True):
            self.assertIn('UNSAFE_IMAGE_PATH',photos.check_photo(self.entry).errors)

    def test_duplicate_identity_and_duplicate_json_keys_fail_closed(self):
        self.write([self.entry,self.entry]);self.assertIsNone(self.public())
        (self.root/'manifest.json').write_text('{"schema_version":1,"schema_version":1,"photos":[]}')
        self.assertIsNone(self.public())

    def test_image_endpoint_caching_head_and_revocation_security(self):
        url=self.public().public()['url'];response=self.client.get(url)
        self.assertEqual(response.status_code,200);self.assertEqual(response['Content-Type'],'image/jpeg')
        self.assertEqual(response['X-Content-Type-Options'],'nosniff');self.assertIn('must-revalidate',response['Cache-Control'])
        self.assertEqual(sha256(response.content).hexdigest(),response['ETag'].strip('"'))
        self.assertEqual(self.client.head(url).content,b'')
        self.assertEqual(self.client.get(url,HTTP_IF_NONE_MATCH=response['ETag']).status_code,304)
        self.entry['review']['status']='DRAFT';self.write()
        self.assertEqual(self.client.get(url,HTTP_IF_NONE_MATCH=response['ETag']).status_code,404)

    def test_image_endpoint_cannot_request_arbitrary_paths_or_unsupported_methods(self):
        url=self.public().public()['url']
        self.assertEqual(self.client.post(url).status_code,405)
        self.assertEqual(self.client.get(url+'?file=../private').status_code,404)
        self.assertEqual(self.client.get(url.replace('/node/','/way/')).status_code,404)
        self.assertEqual(self.client.get(url.replace('/90000001/','/90000002/')).status_code,404)
        self.assertEqual(self.client.get(url.replace(self.public().image.digest,'0'*64)).status_code,404)

    def test_delivery_strips_metadata_without_modifying_original(self):
        exif=Image.Exif();exif[315]='PRIVATE_EXIF_FIXTURE'
        Image.new('RGB',(640,400)).save(self.path,'JPEG',exif=exif)
        original=self.path.read_bytes();self.entry['review']['approved_file_sha256']=sha256(original).hexdigest();self.write()
        response=self.client.get(self.public().public()['url'])
        self.assertEqual(response.status_code,200);self.assertNotIn(b'PRIVATE_EXIF_FIXTURE',response.content)
        self.assertEqual(self.path.read_bytes(),original)

    @patch('apps.community_care.discovery.discover')
    def test_discovery_is_backward_compatible_and_photo_review_is_not_cached(self,discover):
        source={'provider':'openstreetmap_overpass','results':[{'place_id':'osm:node:90000001','photo':{'legacy':'retained'}}],'count':1}
        discover.return_value=source
        path='/api/care/discovery/hospitals/?location=Fixture&latitude=24.59&longitude=73.69'
        response=self.client.get(path).json();self.assertIsNotNone(response['results'][0]['local_photo'])
        self.assertEqual(response['results'][0]['photo'],{'legacy':'retained'});self.assertNotIn('local_photo',source['results'][0])
        self.entry['review']['status']='DRAFT';self.write()
        self.assertIsNone(self.client.get(path).json()['results'][0]['local_photo'])

    def test_management_command_inspects_without_approving_or_writing(self):
        self.entry['review']['status']='DRAFT';self.entry['review']['approved_file_sha256']='';self.write()
        before=(self.root/'manifest.json').read_bytes();out=StringIO()
        call_command('validate_hospital_photos',stdout=out)
        result=json.loads(out.getvalue());self.assertEqual(result['approved_count'],0)
        self.assertEqual(result['entries'][0]['candidate_file_sha256'],sha256(self.path.read_bytes()).hexdigest())
        self.assertEqual((self.root/'manifest.json').read_bytes(),before)
        with self.assertRaises(CommandError):call_command('validate_hospital_photos',strict=True,stdout=StringIO())
