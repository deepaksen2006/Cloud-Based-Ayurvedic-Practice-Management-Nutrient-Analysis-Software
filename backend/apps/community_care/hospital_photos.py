"""Owner-reviewed local OSM photographs. No ORM, uploads, remote fetches or auto-approval."""
from collections import OrderedDict
from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
from threading import RLock
from urllib.parse import urlsplit
import warnings

from django.conf import settings
from PIL import Image, ImageOps, UnidentifiedImageError

MAX_BYTES = 8 * 1024 * 1024
MAX_PIXELS = 16_000_000
TYPES = {'node','way','relation'}
FIELDS = {'osm_type','osm_id','relative_file','facility_name','source_photographer','copyright_owner',
          'rights_basis','license_name','license_url','permission_reference','attribution_text','review'}
REVIEW_FIELDS = {'status','reviewed_by','reviewed_at','identity_confirmed','rights_confirmed','approved_osm_identity','approved_file_sha256'}
_cache, _cache_lock = OrderedDict(), RLock()


@dataclass(frozen=True)
class SafeImage:
    data: bytes
    mime: str
    digest: str
    width: int
    height: int


@dataclass
class PhotoCheck:
    identity: str
    errors: list
    file_sha256: str = ''
    image: SafeImage | None = None
    entry: dict | None = None

    @property
    def approved(self):
        return not self.errors and self.image is not None

    def public(self):
        if not self.approved:
            return None
        kind, number = self.entry['osm_type'], self.entry['osm_id']
        return {'osm_type':kind,'osm_id':number,'sha256':self.image.digest,
                'approval_status':'APPROVED',
                'url':f'/api/care/discovery/hospital-images/{kind}/{number}/{self.image.digest}/',
                'attribution':self.entry['attribution_text'].strip(),'license':self.entry['license_name'].strip(),
                'license_url':self.entry['license_url'].strip() or None}


def photo_root():
    return Path(settings.HOSPITAL_PHOTO_ROOT).resolve()


def identity(entry):
    kind, number = entry.get('osm_type'), entry.get('osm_id')
    if not isinstance(kind,str) or kind not in TYPES or not isinstance(number,int) or isinstance(number,bool) or not 1<=number<=2**63-1:
        return None
    return f'osm:{kind}:{number}'


def _no_duplicate_keys(pairs):
    result = {}
    for key,value in pairs:
        if key in result:
            raise ValueError('duplicate key')
        result[key] = value
    return result


def read_manifest(example=False):
    path = photo_root()/('manifest.example.json' if example else 'manifest.json')
    try:
        if path.is_symlink() or path.is_junction() or path.stat().st_size>512*1024:
            return [],['INVALID_MANIFEST_FILE']
        data = json.loads(path.read_text(encoding='utf-8'),object_pairs_hook=_no_duplicate_keys)
    except FileNotFoundError:
        return [],['MANIFEST_MISSING']
    except (OSError,ValueError):
        return [],['INVALID_MANIFEST_FILE']
    if not isinstance(data,dict) or set(data)!={'schema_version','photos'} or type(data['schema_version']) is not int or data['schema_version']!=1:
        return [],['INVALID_MANIFEST_SCHEMA']
    entries = data['photos']
    if not isinstance(entries,list) or len(entries)>128 or any(not isinstance(e,dict) for e in entries):
        return [],['INVALID_MANIFEST_SCHEMA']
    ids = [identity(e) for e in entries]
    if None in ids or len(set(ids))!=len(ids):
        return [],['INVALID_OR_DUPLICATE_OSM_IDENTITY']
    return entries,[]


def _text(value,limit=1000):
    return isinstance(value,str) and len(value)<=limit and not any(ord(c)<32 for c in value)


def _license_valid(entry):
    name,url = entry['license_name'].strip(),entry['license_url'].strip()
    if entry['rights_basis']=='PERMISSION':
        return bool(name) and len(entry['permission_reference'].strip())>=10 and (not url or _safe_https(url))
    expected = {'CC BY 4.0':'/licenses/by/4.0/','CC BY-SA 4.0':'/licenses/by-sa/4.0/',
                'CC BY 3.0':'/licenses/by/3.0/','CC BY-SA 3.0':'/licenses/by-sa/3.0/',
                'CC0 1.0':'/publicdomain/zero/1.0/','Public domain':'/publicdomain/mark/1.0/'}
    if entry['rights_basis']!='LICENSE' or name not in expected or not _safe_https(url):
        return False
    parsed = urlsplit(url)
    return parsed.hostname in {'creativecommons.org','www.creativecommons.org'} and parsed.path.rstrip('/')==expected[name].rstrip('/')


def _safe_https(value):
    try:
        url = urlsplit(value)
        return url.scheme=='https' and bool(url.hostname) and not url.username and not url.password and not url.fragment and not url.query
    except ValueError:
        return False


def _safe_path(entry):
    relative = entry['relative_file']
    kind,number = entry['osm_type'],entry['osm_id']
    # One city folder, exact element identity filename, no slashes/escapes/URLs supplied by a request.
    if not re.fullmatch(rf'[a-z][a-z0-9_-]{{0,63}}/{kind}_{number}\.(jpg|jpeg|png|webp)',relative):
        return None
    root = photo_root()
    candidate = root/relative
    if any(p.is_symlink() or p.is_junction() for p in (candidate,candidate.parent)):
        return None
    try:
        candidate.resolve().relative_to(root)
    except (ValueError,OSError):
        return None
    return candidate


def _decode(data):
    key = sha256(data).hexdigest()
    with _cache_lock:
        if key in _cache:
            _cache.move_to_end(key)
            return _cache[key]
    with warnings.catch_warnings():
        warnings.simplefilter('error',Image.DecompressionBombWarning)
        with Image.open(BytesIO(data)) as probe:
            fmt,width,height = probe.format,probe.width,probe.height
            if fmt not in {'JPEG','PNG','WEBP'} or getattr(probe,'n_frames',1)!=1:
                raise ValueError('INVALID_IMAGE_FORMAT')
            if not (320<=width<=6000 and 180<=height<=6000 and width*height<=MAX_PIXELS):
                raise ValueError('INVALID_IMAGE_DIMENSIONS')
            probe.verify()
        with Image.open(BytesIO(data)) as original:
            original.load()
            # Preserve original files. Delivery strips EXIF/GPS and non-image trailing data.
            oriented = ImageOps.exif_transpose(original)
            clean = Image.new('RGBA' if ('A' in oriented.getbands() or 'transparency' in oriented.info) and fmt!='JPEG' else 'RGB',oriented.size)
            clean.paste(oriented)
            width,height = clean.size
            out = BytesIO()
            clean.save(out,format=fmt,**({'quality':90} if fmt in {'JPEG','WEBP'} else {}))
            encoded = out.getvalue()
    if len(encoded)>MAX_BYTES:
        raise ValueError('IMAGE_TOO_LARGE')
    result = SafeImage(encoded,{'JPEG':'image/jpeg','PNG':'image/png','WEBP':'image/webp'}[fmt],
                       sha256(encoded).hexdigest(),width,height)
    with _cache_lock:
        _cache[key] = result
        while len(_cache)>8 or sum(len(v.data) for v in _cache.values())>32*1024*1024:
            _cache.popitem(last=False)
    return result


def check_photo(entry,inspect_pending=False):
    result = PhotoCheck(identity(entry) or 'invalid',[],entry=entry)
    if not identity(entry):
        result.errors.append('INVALID_OSM_IDENTITY');return result
    if set(entry)!=FIELDS or any(not _text(entry.get(f)) for f in FIELDS-{'osm_type','osm_id','review'}):
        result.errors.append('INVALID_ENTRY_SCHEMA');return result
    review = entry['review']
    if not isinstance(review,dict) or set(review)!=REVIEW_FIELDS:
        result.errors.append('INVALID_REVIEW_SCHEMA');return result
    approved = review.get('status')=='APPROVED'
    if not approved:
        result.errors.append('UNAPPROVED')
        if not inspect_pending:
            return result
    if (not entry['facility_name'].strip() or not entry['source_photographer'].strip() or not entry['copyright_owner'].strip()
        or not entry['attribution_text'].strip() or not _license_valid(entry)):
        result.errors.append('INCOMPLETE_USAGE_RIGHTS')
    try:
        reviewed = datetime.fromisoformat(review['reviewed_at'])
        dated = reviewed.tzinfo is not None and reviewed<=datetime.now(timezone.utc)
    except (ValueError,TypeError,KeyError):
        dated = False
    if (not _text(review.get('reviewed_by')) or not review['reviewed_by'].strip() or not dated
        or review.get('identity_confirmed') is not True or review.get('rights_confirmed') is not True):
        result.errors.append('INCOMPLETE_HUMAN_REVIEW')
    if review.get('approved_osm_identity')!=result.identity:
        result.errors.append('APPROVAL_IDENTITY_MISMATCH')
    path = _safe_path(entry)
    if path is None:
        result.errors.append('UNSAFE_IMAGE_PATH');return result
    try:
        if not path.is_file():
            raise FileNotFoundError
        if path.stat().st_size>MAX_BYTES:
            result.errors.append('IMAGE_TOO_LARGE');return result
        # Bounded read also covers concurrent file growth after stat().
        with path.open('rb') as stream:
            data = stream.read(MAX_BYTES+1)
        if not data or len(data)>MAX_BYTES:
            result.errors.append('IMAGE_TOO_LARGE');return result
        result.file_sha256 = sha256(data).hexdigest()
        result.image = _decode(data)
        formats = {'image/jpeg':{'.jpg','.jpeg'},'image/png':{'.png'},'image/webp':{'.webp'}}
        if path.suffix.lower() not in formats[result.image.mime]:
            result.errors.append('EXTENSION_CONTENT_MISMATCH')
    except FileNotFoundError:
        result.errors.append('IMAGE_MISSING')
    except (UnidentifiedImageError,OSError,ValueError,Image.DecompressionBombError,Image.DecompressionBombWarning) as error:
        code = str(error) if isinstance(error,ValueError) and str(error) in {'INVALID_IMAGE_FORMAT','INVALID_IMAGE_DIMENSIONS','IMAGE_TOO_LARGE'} else 'INVALID_IMAGE_CONTENT'
        result.errors.append(code)
    if review.get('approved_file_sha256')!=result.file_sha256 or not re.fullmatch('[a-f0-9]{64}',str(review.get('approved_file_sha256',''))):
        result.errors.append('APPROVAL_FILE_HASH_MISMATCH')
    return result


def approved_photos(identities):
    if not settings.HOSPITAL_LOCAL_PHOTOS_ENABLED:
        return {}
    entries,errors = read_manifest()
    if errors:
        return {}
    result = {}
    for entry in entries:
        key = identity(entry)
        if key in identities:
            checked = check_photo(entry)
            if checked.approved:
                result[key] = checked
    return result


def attach_local_photos(data):
    """Outside the six-hour OSM cache: approval changes take effect on the next API request."""
    rows = data.get('results',[])
    approved = approved_photos({row.get('place_id') for row in rows})
    return {**data,'results':[{**row,'local_photo':approved[row['place_id']].public() if row.get('place_id') in approved else None} for row in rows]}
