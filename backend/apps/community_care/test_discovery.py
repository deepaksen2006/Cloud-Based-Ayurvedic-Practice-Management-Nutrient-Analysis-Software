"""Isolated fixtures: no external calls, live records or review decisions."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch,Mock
from django.test import SimpleTestCase,override_settings,TestCase
from django.core.cache import cache
from rest_framework.test import APIClient
from . import discovery as d
from .models import Hospital,VerificationAudit,GeocodingRun


def place(identity=1,lat=24.59,lon=73.69,**tags):
    return {'type':'node','id':identity,'lat':lat,'lon':lon,'tags':{'name':'Synthetic Ayurveda clinic',
        'amenity':'clinic','addr:city':'Synthetic city','addr:state':'Synthetic state',**tags}}


class DiscoveryTests(SimpleTestCase):
    def setUp(self):
        self.folder = TemporaryDirectory()
        self.settings = override_settings(HOSPITAL_DISCOVERY_CACHE_DIR=Path(self.folder.name),
            HOSPITAL_DISCOVERY_RADIUS_KM=20,HOSPITAL_DISCOVERY_DAILY_BUDGET=40)
        self.settings.enable()
    def tearDown(self):
        self.settings.disable();self.folder.cleanup()

    def test_general_hospitals_and_ayurveda_shops_are_not_facilities(self):
        self.assertIsNone(d.normalize_place(place(name='General hospital'),(24.59,73.69)))
        self.assertIsNone(d.normalize_place(place(amenity='pharmacy'),(24.59,73.69)))
        self.assertIsNotNone(d.normalize_place(place(name='Synthetic centre',healthcare='alternative',
            **{'healthcare:speciality':'ayurveda'}),(24.59,73.69)))

    def test_missing_and_nonfinite_coordinates_never_get_directions(self):
        for lat in [None,float('nan'),float('inf'),True,91,'24.5']:
            self.assertIsNone(d.normalize_place(place(lat=lat),(24.59,73.69)))
        self.assertIsNone(d.normalize_place(place(lat=25.59),(24.59,73.69)))

    def test_public_provenance_does_not_infer_address_or_verified_identity(self):
        p=place();p['tags']={'name':'आयुर्वेद चिकित्सा','healthcare':'clinic'}
        row=d.normalize_place(p,(24.59,73.69))
        self.assertEqual(row['place_id'],'osm:node:1');self.assertEqual(row['city'],'');self.assertEqual(row['address'],'')
        self.assertEqual(row['listing_type'],'EXTERNAL_PUBLIC');self.assertFalse(row['booking_enabled'])
        self.assertNotIn('verification_status',row)

    def test_way_center_is_labelled_and_disused_facility_hidden(self):
        p=place();p.update(type='way',center={'lat':24.59,'lon':73.69})
        self.assertEqual(d.normalize_place(p,(24.59,73.69))['coordinate_source'],'OSM_GEOMETRY_CENTER')
        self.assertIsNone(d.normalize_place(place(disused='yes'),(24.59,73.69)))

    def test_invalid_centers_never_call_overpass(self):
        for lat,lon in [(float('nan'),73),(91,73),(24,-90),(True,73)]:
            with self.assertRaises(d.DiscoveryError):d.discover('Fixture',lat,lon)

    def test_zero_radius_or_excessive_radius_rejected(self):
        for value in [0,21,float('inf')]:
            with override_settings(HOSPITAL_DISCOVERY_RADIUS_KM=value):
                with self.assertRaises(d.DiscoveryError):d.radius()

    @patch.object(d,'fetch_json',return_value={'elements':[]})
    def test_bounded_overpass_query_has_healthcare_and_ayurveda_filters(self,fetch):
        with d.provider_lock():d.overpass({'latitude':24.59,'longitude':73.69})
        query=fetch.call_args.kwargs['body']['data']
        for value in ['around:20000','healthcare:speciality','ayurved','[timeout:8]','out center tags 200']:
            self.assertIn(value,query)
        self.assertIn(')->.facilities;',query);self.assertIn('nwr.facilities',query)
        self.assertEqual(query.count('around:'),2)

    @patch.object(d,'commons_photos')
    @patch.object(d,'overpass')
    def test_cache_coalesces_and_sorts_provider_ids_without_database(self,overpass,photos):
        overpass.return_value={'elements':[place(2,lat=24.6),place(),place()]}
        first=d.discover('Synthetic',24.59,73.69);second=d.discover('Synthetic',24.59,73.69)
        self.assertEqual(first['count'],2);self.assertEqual(first['results'][0]['place_id'],'osm:node:1')
        self.assertTrue(second['cached']);self.assertEqual(overpass.call_count,1)

    @patch.object(d,'fetch_json',side_effect=d.DiscoveryError('RATE_LIMITED',429,retry_after=180))
    def test_rate_limit_is_not_retried_or_evaded(self,fetch):
        with d.provider_lock():
            with self.assertRaises(d.DiscoveryError):d.overpass({'latitude':24.59,'longitude':73.69})
        self.assertEqual(fetch.call_count,1)
        self.assertGreater(d.cached('budget',604800)['cooldown'],d.time.time()+170)
        with self.assertRaises(d.DiscoveryError):d.discover('Another city',24.59,73.69)

    @override_settings(HOSPITAL_DISCOVERY_DAILY_BUDGET=1)
    def test_global_daily_budget_counts_attempts(self):
        with d.provider_lock():
            d.budget()
            with patch.object(d.time,'time',return_value=d.time.time()+3):
                with self.assertRaises(d.DiscoveryError) as error:d.budget()
        self.assertEqual(error.exception.code,'DAILY_LIMIT')

    @patch.object(d,'fetch_json',return_value={'elements':[],'remark':'timeout'})
    @patch.object(d.time,'sleep')
    def test_partial_timeout_is_error_not_empty_success(self,sleep,fetch):
        with d.provider_lock(),patch.object(d,'budget'):
            with self.assertRaises(d.DiscoveryError):d.overpass({'latitude':24.59,'longitude':73.69})
        self.assertEqual(fetch.call_count,2)

    @patch.object(d.time,'sleep')
    @patch.object(d,'budget')
    @patch.object(d,'fetch_json')
    def test_transient_failure_uses_distinct_fallback_and_skips_open_circuit(self,fetch,budget,sleep):
        fetch.side_effect=[d.DiscoveryError('PROVIDER_UNAVAILABLE',diagnostic='TIMEOUT'),{'elements':[]}]
        with d.provider_lock():result=d.overpass({'latitude':24.59,'longitude':73.69})
        first,second=d.endpoints()
        self.assertEqual([call.args[0] for call in fetch.call_args_list],[first,second])
        self.assertEqual(result['_source_host'],d.urlparse(second).hostname)
        self.assertGreater(d.cached(d.health_key(first),86400)['retry_at'],d.time.time())
        fetch.reset_mock();fetch.side_effect=None;fetch.return_value={'elements':[]}
        with d.provider_lock():d.overpass({'latitude':24.59,'longitude':73.69})
        fetch.assert_called_once();self.assertEqual(fetch.call_args.args[0],second)

    @patch.object(d,'fetch_json')
    def test_all_open_circuits_do_not_generate_health_probe_requests(self,fetch):
        for endpoint in d.endpoints():d.mark_failure(endpoint,d.DiscoveryError('PROVIDER_UNAVAILABLE'))
        with self.assertRaises(d.DiscoveryError) as error:d.overpass({'latitude':24.59,'longitude':73.69})
        self.assertEqual(error.exception.diagnostic,'CIRCUIT_OPEN');fetch.assert_not_called()

    @patch.object(d.time,'sleep')
    @patch.object(d,'budget')
    @patch.object(d,'fetch_json',return_value={'elements':[None]})
    def test_malformed_objects_are_not_successful_empty_searches(self,fetch,budget,sleep):
        fetch.side_effect=[{'elements':[None]},{'elements':[{'type':[],'id':1,'tags':{}}]}]
        with d.provider_lock():
            with self.assertRaises(d.DiscoveryError) as error:d.overpass({'latitude':24.59,'longitude':73.69})
        self.assertEqual(error.exception.code,'INVALID_PROVIDER_RESPONSE')
        self.assertEqual(fetch.call_count,2)

    @patch.object(d,'budget')
    @patch.object(d,'fetch_json')
    def test_provider_query_remarks_are_classified_without_echoing_details(self,fetch,budget):
        for index,(message,diagnostic,code) in enumerate([
            ('runtime error: Query timed out SECRET_URL','QUERY_TIMEOUT','PROVIDER_UNAVAILABLE'),
            ('runtime error: out of memory SECRET_URL','QUERY_MEMORY_LIMIT','PROVIDER_UNAVAILABLE'),
            ('parse error: SECRET_URL','QUERY_PARSE_ERROR','INVALID_PROVIDER_QUERY')]):
            fetch.return_value={'elements':[],'remark':message}
            with override_settings(HOSPITAL_DISCOVERY_OVERPASS_URL=f'https://example.test/{index}'):
                with self.assertLogs(d.logger,level='WARNING') as logs:
                    with d.provider_lock():
                        with self.assertRaises(d.DiscoveryError) as error:d.overpass({'latitude':24.59,'longitude':73.69})
            self.assertEqual(error.exception.diagnostic,diagnostic);self.assertEqual(error.exception.code,code)
            self.assertNotIn('SECRET',' '.join(logs.output));self.assertNotIn('SECRET',str(error.exception))

    @patch.object(d,'fetch_json',side_effect=d.DiscoveryError('ENDPOINT_DENIED',diagnostic='HTTP_403',http_status=403))
    def test_access_denial_is_not_evaded_by_switching_providers(self,fetch):
        with d.provider_lock():
            with self.assertRaises(d.DiscoveryError):d.overpass({'latitude':24.59,'longitude':73.69})
        self.assertEqual(fetch.call_count,1)

    @patch.object(d.requests,'request')
    def test_transport_classification_respects_tls_and_sanitizes_details(self,request):
        cases=[(d.requests.exceptions.SSLError('SECRET_URL'),'TLS_ERROR'),
               (d.requests.Timeout('SECRET_URL'),'TIMEOUT'),
               (d.requests.ConnectionError('SECRET_URL'),'CONNECTION_ERROR')]
        for exception,diagnostic in cases:
            request.side_effect=exception
            with self.assertRaises(d.DiscoveryError) as error:d.fetch_json('https://example.test/SECRET_PATH')
            self.assertEqual(error.exception.diagnostic,diagnostic);self.assertNotIn('SECRET',str(error.exception))
            self.assertIsNot(request.call_args.kwargs.get('verify'),False)
            self.assertFalse(request.call_args.kwargs['allow_redirects'])

    @patch.object(d.requests,'request')
    def test_http_denial_rate_limit_query_error_and_5xx_are_distinct(self,request):
        response=request.return_value.__enter__.return_value
        response.headers={}
        for status,code in [(400,'INVALID_PROVIDER_QUERY'),(403,'ENDPOINT_DENIED'),(406,'RATE_LIMITED'),
                            (429,'RATE_LIMITED'),(502,'PROVIDER_UNAVAILABLE')]:
            response.status_code=status
            with self.assertRaises(d.DiscoveryError) as error:d.fetch_json('https://example.test')
            self.assertEqual(error.exception.code,code);self.assertEqual(error.exception.http_status,status)
            if status in {406,429}:self.assertGreaterEqual(error.exception.retry_after,30)

    @override_settings(HOSPITAL_DISCOVERY_OVERPASS_URL='https://example.test/SECRET_ENDPOINT')
    @patch.object(d,'fetch_json',side_effect=d.DiscoveryError('PROVIDER_UNAVAILABLE',diagnostic='TIMEOUT'))
    def test_diagnostics_log_host_and_category_without_endpoint_path(self,fetch):
        with self.assertLogs(d.logger,level='WARNING') as logs:
            with d.provider_lock():
                with self.assertRaises(d.DiscoveryError):d.overpass({'latitude':24.59,'longitude':73.69})
        output=' '.join(logs.output)
        self.assertIn('example.test',output);self.assertIn('TIMEOUT',output);self.assertNotIn('SECRET',output)
        self.assertEqual(fetch.call_count,1)

    def test_endpoint_validation_deduplicates_hosts_and_rejects_unsafe_configuration(self):
        with override_settings(HOSPITAL_DISCOVERY_OVERPASS_URL='',HOSPITAL_DISCOVERY_OVERPASS_URLS=(
            'https://one.test/a','https://one.test/b','https://two.test/a')):
            self.assertEqual(d.endpoints(),['https://one.test/a','https://two.test/a'])
        for value in ['http://one.test/api','https://user:secret@one.test/api','https://one.test/api?key=secret']:
            with override_settings(HOSPITAL_DISCOVERY_OVERPASS_URL=value):
                with self.assertRaises(d.DiscoveryError):d.endpoints()

    @patch.object(d.requests,'request',side_effect=d.requests.Timeout('SECRET_PROVIDER_URL'))
    def test_transport_errors_do_not_expose_raw_exception(self,request):
        with self.assertRaises(d.DiscoveryError) as error:d.fetch_json('https://example.test')
        self.assertNotIn('SECRET',str(error.exception))

    @patch.object(d,'fetch_json')
    def test_commons_requires_explicit_file_and_compatible_attributed_image(self,fetch):
        row=d.normalize_place(place(wikimedia_commons='File:Synthetic clinic.jpg'),(24.59,73.69))
        metadata={'LicenseShortName':{'value':'CC BY-SA 4.0'},'LicenseUrl':{'value':'https://creativecommons.org/licenses/by-sa/4.0/'},'Artist':{'value':'<a>Fixture author</a>'}}
        info={'mime':'image/jpeg','thumburl':'https://upload.wikimedia.org/synthetic.jpg','extmetadata':metadata}
        fetch.return_value={'query':{'pages':{'1':{'title':'File:Synthetic clinic.jpg','imageinfo':[info]}}}}
        d.commons_photos([row]);self.assertEqual(row['photo']['author'],'Fixture author')
        row['photo']=None;metadata['LicenseShortName']['value']='CC BY-NC 4.0'
        d.commons_photos([row]);self.assertIsNone(row['photo'])

    @patch.object(d,'fetch_json')
    def test_random_image_url_and_category_do_not_supply_photograph(self,fetch):
        row=d.normalize_place(place(image='https://random.test/photo.jpg',wikimedia_commons='Category:Clinics'),(24.59,73.69))
        d.commons_photos([row]);fetch.assert_not_called();self.assertIsNone(row['photo'])

    @patch.object(d,'fetch_json')
    def test_malformed_optional_image_metadata_keeps_place_without_photo(self,fetch):
        row=d.normalize_place(place(wikimedia_commons='File:Synthetic clinic.jpg'),(24.59,73.69))
        for response in [{'query':None},{'query':{'pages':{'1':{'imageinfo':[None]}}}},
                         {'query':{'pages':{'1':{'imageinfo':[{'extmetadata':None}]}}}},
                         {'query':{'pages':{'1':{'imageinfo':[{'extmetadata':{'LicenseUrl':None}}]}}}}]:
            fetch.return_value=response
            d.commons_photos([row]);self.assertIsNone(row['photo'])


class DiscoveryAPITests(TestCase):
    def setUp(self):
        cache.clear();self.client=APIClient()

    @patch.object(d,'discover')
    def test_input_validation_cannot_override_radius_or_inject_coordinates(self,discover):
        for query in ['', '?location=x','?location=123','?location=City&radius_km=100',
                      '?location=City&location=Other','?location=City%00']:
            self.assertEqual(self.client.get('/api/care/discovery/hospitals/'+query).status_code,400)
        discover.assert_not_called()

    @patch.object(d,'discover',return_value={'provider':'openstreetmap_overpass','results':[],'count':0})
    def test_public_endpoint_never_writes_or_publishes_internal_hospitals(self,discover):
        Hospital.objects.create(name='Isolated private fixture',address='Fixture',city='Fixture',state='Fixture',postal_code='000001')
        before=(Hospital.objects.count(),VerificationAudit.objects.count(),GeocodingRun.objects.count())
        self.client.credentials(HTTP_AUTHORIZATION='Bearer expired-synthetic')
        response=self.client.get('/api/care/discovery/hospitals/?location=Fixture&latitude=24.59&longitude=73.69')
        self.assertEqual(response.status_code,200);self.assertIn('no-store',response['Cache-Control'])
        self.assertEqual(before,(Hospital.objects.count(),VerificationAudit.objects.count(),GeocodingRun.objects.count()))
        self.assertEqual(Hospital.objects.get().verification_status,'DRAFT')
        self.client.credentials()
        self.assertEqual(self.client.get('/api/care/hospitals/').data['count'],0)

    @patch.object(d,'discover',side_effect=d.DiscoveryError('GEOCODING_UNAVAILABLE'))
    def test_unavailable_provider_is_generic_retryable_response(self,discover):
        r=self.client.get('/api/care/discovery/hospitals/?location=Fixture&latitude=24.59&longitude=73.69')
        self.assertEqual(r.status_code,503);self.assertEqual(r.data['code'],'GEOCODING_UNAVAILABLE')

    @patch.object(d,'discover',return_value={'count':0})
    def test_anonymous_throttle_is_enforced(self,discover):
        codes=[self.client.get('/api/care/discovery/hospitals/?location=Fixture&latitude=24.59&longitude=73.69').status_code for _ in range(7)]
        self.assertEqual(codes[-1],429);self.assertEqual(discover.call_count,6)
