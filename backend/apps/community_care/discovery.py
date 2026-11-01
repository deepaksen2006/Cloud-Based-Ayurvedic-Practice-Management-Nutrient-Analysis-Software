"""Free external discovery. Public OSM/Commons data only; never imports ORM models.

Disk cache/locks coordinate workers on this host and bound public-provider usage.
No Google Places, billing credentials, hospital writes, verification or booking.
"""
from contextlib import contextmanager
from datetime import datetime, timezone
from hashlib import sha256
from html.parser import HTMLParser
import json
import logging
import math
import re
import time
from urllib.parse import quote, urlparse
from email.utils import parsedate_to_datetime

from django.conf import settings
from filelock import FileLock, Timeout
import requests

AYURVEDA = re.compile(r'ayurved|आयुर्वेद',re.I)
FACILITIES = {'hospital','clinic','doctors','doctor','centre','alternative'}
ATTRIBUTION = '© OpenStreetMap contributors · ODbL'
logger = logging.getLogger(__name__)


class DiscoveryError(Exception):
    def __init__(self,code,status=503,retry_after=0,*,diagnostic=None,http_status=None):
        self.code,self.status,self.retry_after = code,status,retry_after
        self.diagnostic,self.http_status = diagnostic or code,http_status
        super().__init__(code)


def radius():
    value = settings.HOSPITAL_DISCOVERY_RADIUS_KM
    if not math.isfinite(value) or not 1 <= value <= 20:
        raise DiscoveryError('CONFIGURATION_ERROR')
    return value


def cache_dir():
    folder = settings.HOSPITAL_DISCOVERY_CACHE_DIR
    folder.mkdir(parents=True,exist_ok=True)
    return folder


def cached(key,ttl):
    try:
        data = json.loads((cache_dir()/(key+'.json')).read_text(encoding='utf-8'))
        return data['value'] if time.time()-data['written'] < ttl else None
    except (OSError,ValueError,KeyError):
        return None


def store(key,value):
    folder = cache_dir()
    temporary = folder/(key+'.tmp')
    temporary.write_text(json.dumps({'written':time.time(),'value':value}),encoding='utf-8')
    temporary.replace(folder/(key+'.json'))


@contextmanager
def provider_lock():
    try:
        with FileLock(str(cache_dir()/'provider.lock'),timeout=0):
            yield
    except Timeout:
        raise DiscoveryError('RATE_LIMITED',429) from None
    except OSError:
        raise DiscoveryError('SERVICE_UNAVAILABLE') from None


def budget():
    """Must hold provider.lock. Counts every physical Overpass attempt, including failures."""
    today = datetime.now(timezone.utc).strftime('%Y%m%d')
    key = 'budget'
    state = cached(key,604800) or {}
    if state.get('day') != today:
        state = {'day':today,'count':0,'last':0,'cooldown':state.get('cooldown',0)}
    if state.get('cooldown',0)>time.time() or time.time()-state.get('last',0)<2:
        raise DiscoveryError('RATE_LIMITED',429)
    limit = max(1,min(40,settings.HOSPITAL_DISCOVERY_DAILY_BUDGET))
    if state['count']>=limit:
        raise DiscoveryError('DAILY_LIMIT',429)
    state.update(count=state['count']+1,last=time.time())
    store(key,state)


def cooldown(seconds):
    state = cached('budget',604800) or {}
    state['cooldown'] = time.time()+max(60,seconds)
    store('budget',state)


def point(lat,lon):
    return (isinstance(lat,(float,int)) and not isinstance(lat,bool) and isinstance(lon,(float,int))
            and not isinstance(lon,bool) and math.isfinite(lat) and math.isfinite(lon)
            and -90<=lat<=90 and -180<=lon<=180)


def distance(a,b):
    x,y = math.radians(a[0]),math.radians(b[0])
    d = math.sin((y-x)/2)**2 + math.cos(x)*math.cos(y)*math.sin(math.radians(b[1]-a[1])/2)**2
    return 6371.0088*2*math.asin(min(1,math.sqrt(d)))


def fetch_json(url,*,body=None,params=None,timeout=25):
    try:
        with requests.request('POST' if body else 'GET',url,data=body,params=params,
                              headers={'User-Agent':settings.HOSPITAL_DISCOVERY_USER_AGENT,'Accept':'application/json'},timeout=(3,timeout),stream=True,allow_redirects=False) as response:
            if response.status_code!=200:
                value = response.headers.get('Retry-After','60' if response.status_code==429 else '30' if response.status_code==406 else '0')
                try:
                    delay = max(0,int(value))
                except (ValueError,TypeError):
                    try: delay = max(0,parsedate_to_datetime(value).timestamp()-time.time())
                    except (ValueError,TypeError,OverflowError): delay = 3600
                code = ('RATE_LIMITED' if response.status_code in {406,429} else
                        'INVALID_PROVIDER_QUERY' if response.status_code==400 else
                        'ENDPOINT_DENIED' if response.status_code in {401,403} else
                        'CONFIGURATION_ERROR' if 300<=response.status_code<500 else 'PROVIDER_UNAVAILABLE')
                raise DiscoveryError(code,429 if code=='RATE_LIMITED' else 503,retry_after=delay,
                                     diagnostic=f'HTTP_{response.status_code}',http_status=response.status_code)
            chunks,size = [],0
            for chunk in response.iter_content(16384):
                size+=len(chunk)
                if size>4_000_000:
                    raise DiscoveryError('INVALID_PROVIDER_RESPONSE',502)
                chunks.append(chunk)
            try:
                data = json.loads(b''.join(chunks))
            except ValueError:
                raise DiscoveryError('INVALID_PROVIDER_RESPONSE',502,diagnostic='INVALID_JSON') from None
            if not isinstance(data,dict):
                raise DiscoveryError('INVALID_PROVIDER_RESPONSE',502)
            return data
    except requests.exceptions.SSLError:
        raise DiscoveryError('PROVIDER_UNAVAILABLE',diagnostic='TLS_ERROR') from None
    except requests.Timeout:
        raise DiscoveryError('PROVIDER_UNAVAILABLE',diagnostic='TIMEOUT') from None
    except requests.ConnectionError:
        raise DiscoveryError('PROVIDER_UNAVAILABLE',diagnostic='CONNECTION_ERROR') from None
    except requests.RequestException:
        raise DiscoveryError('PROVIDER_UNAVAILABLE',diagnostic='TRANSPORT_ERROR') from None


def endpoints():
    """Owner-controlled HTTPS endpoints, not request input; no credentials or redirects."""
    legacy = settings.HOSPITAL_DISCOVERY_OVERPASS_URL
    configured = (legacy,) if legacy else settings.HOSPITAL_DISCOVERY_OVERPASS_URLS
    if not isinstance(configured,(tuple,list)) or not 1<=len(configured)<=3:
        raise DiscoveryError('CONFIGURATION_ERROR')
    unique,hosts = [],set()
    for endpoint in configured:
        parsed = urlparse(endpoint)
        if (parsed.scheme!='https' or not parsed.hostname or parsed.username or parsed.password
            or parsed.query or parsed.fragment):
            raise DiscoveryError('CONFIGURATION_ERROR')
        if parsed.hostname not in hosts:
            unique.append(endpoint);hosts.add(parsed.hostname)
    return unique


def health_key(endpoint):
    return 'endpoint-'+sha256(endpoint.encode()).hexdigest()


def mark_failure(endpoint,error):
    previous = cached(health_key(endpoint),86400) or {}
    failures = min(4,previous.get('failures',0)+1)
    store(health_key(endpoint),{'failures':failures,'retry_at':time.time()+min(1800,300*2**(failures-1)),
                              'diagnostic':error.diagnostic,'http_status':error.http_status})


def overpass_query(center):
    lat,lon = center['latitude'],center['longitude']
    around = f'(around:{int(radius()*1000)},{lat:.6f},{lon:.6f})'
    # Build one small local set before name regex evaluation; do not repeat
    # radius/global name scans for every Ayurveda branch.
    return ('[out:json][timeout:8][maxsize:33554432];('
        f'nwr{around}["healthcare"~"^(hospital|clinic|doctor|centre|alternative)$"];'
        f'nwr{around}["amenity"~"^(hospital|clinic|doctors)$"];'
        ')->.facilities;('
        'nwr.facilities[~"^name(:en)?$"~"ayurved|आयुर्वेद",i];'
        'nwr.facilities["healthcare:speciality"~"ayurved",i];'
        'nwr.facilities["alternative"~"ayurved",i];'
        ');out center tags 200;')


def overpass(center):
    available = [endpoint for endpoint in endpoints()
                 if (cached(health_key(endpoint),86400) or {}).get('retry_at',0)<=time.time()]
    if not available:
        raise DiscoveryError('PROVIDER_UNAVAILABLE',diagnostic='CIRCUIT_OPEN')
    query = overpass_query(center)
    for attempt,endpoint in enumerate(available[:2]):
        if attempt:
            time.sleep(2)
        budget()
        start = time.monotonic()
        try:
            data = fetch_json(endpoint,body={'data':query})
            remark = data.get('remark')
            if remark:
                # Classify, but never log/return raw provider text (it may echo a private URL).
                message = remark.casefold() if isinstance(remark,str) else ''
                if 'parse error' in message or 'static error' in message:
                    raise DiscoveryError('INVALID_PROVIDER_QUERY',diagnostic='QUERY_PARSE_ERROR')
                diagnostic = ('QUERY_MEMORY_LIMIT' if 'memory' in message else
                              'QUERY_TIMEOUT' if 'timed out' in message or 'timeout' in message else 'PARTIAL_RESPONSE')
                raise DiscoveryError('PROVIDER_UNAVAILABLE',diagnostic=diagnostic)
            if not isinstance(data.get('elements'),list):
                raise DiscoveryError('INVALID_PROVIDER_RESPONSE',502,diagnostic='MISSING_ELEMENTS')
            if any(not isinstance(item,dict) or not isinstance(item.get('type'),str)
                   or item.get('type') not in {'node','way','relation'}
                   or not isinstance(item.get('id'),int) or isinstance(item.get('id'),bool)
                   or item['id']<=0 or not isinstance(item.get('tags'),dict) for item in data['elements']):
                raise DiscoveryError('INVALID_PROVIDER_RESPONSE',502,diagnostic='INVALID_ELEMENTS')
            store(health_key(endpoint),{'failures':0,'retry_at':0})
            data['_source_host'] = urlparse(endpoint).hostname
            logger.info('hospital_discovery_provider_success host=%s elapsed_ms=%d',
                        urlparse(endpoint).hostname,int((time.monotonic()-start)*1000))
            return data
        except DiscoveryError as error:
            logger.warning('hospital_discovery_provider_failure host=%s diagnostic=%s http_status=%s elapsed_ms=%d',
                           urlparse(endpoint).hostname,error.diagnostic,error.http_status,int((time.monotonic()-start)*1000))
            mark_failure(endpoint,error)
            if error.status==429:
                cooldown(error.retry_after)
                raise
            if error.retry_after>2:
                cooldown(error.retry_after)
                raise
            if attempt==len(available[:2])-1 or error.code not in {'PROVIDER_UNAVAILABLE','INVALID_PROVIDER_RESPONSE'}:
                raise


def text(value,limit=300):
    return value.strip()[:limit] if isinstance(value,str) else ''


def normalize_place(raw,center):
    if not isinstance(raw,dict) or not isinstance(raw.get('type'),str) or raw.get('type') not in {'node','way','relation'}:
        return None
    identity,tags = raw.get('id'),raw.get('tags')
    if not isinstance(identity,int) or isinstance(identity,bool) or identity<=0 or not isinstance(tags,dict):
        return None
    name = text(tags.get('name:en') or tags.get('name'))
    healthcare,amenity = text(tags.get('healthcare')),text(tags.get('amenity'))
    facility = healthcare in FACILITIES or amenity in {'hospital','clinic','doctors'}
    named_ayurveda = AYURVEDA.search(' '.join(text(tags.get(k)) for k in ('name','name:en')))
    specialties = re.split(r'[;,]',text(tags.get('healthcare:speciality'))+';'+text(tags.get('alternative')))
    specialty_ayurveda = any(s.strip().casefold() in {'ayurveda','ayurvedic','ayurved'} for s in specialties)
    if not name or not facility or not (named_ayurveda or specialty_ayurveda):
        return None
    if tags.get('disused')=='yes' or tags.get('abandoned')=='yes' or healthcare in {'no','disused'}:
        return None
    center_data = raw.get('center') if isinstance(raw.get('center'),dict) else {}
    lat,lon = (raw.get('lat'),raw.get('lon')) if raw['type']=='node' else (center_data.get('lat'),center_data.get('lon'))
    if not point(lat,lon):
        return None
    km = distance(center,(lat,lon))
    if km>radius():
        return None
    city,state = text(tags.get('addr:city')),text(tags.get('addr:state'))
    street = ' '.join(filter(None,(text(tags.get('addr:housenumber')),text(tags.get('addr:street')))))
    address = text(tags.get('addr:full'),800) or ', '.join(dict.fromkeys(filter(None,
        (street,text(tags.get('addr:suburb')),city,state,text(tags.get('addr:postcode'))))))
    ref = text(tags.get('wikimedia_commons'),240)
    return {'provider':'openstreetmap','place_id':f"osm:{raw['type']}:{identity}",'name':name,'city':city,'state':state,
        'address':address,'latitude':lat,'longitude':lon,'distance_km':round(km,4),'photo':None,
        'source_url':f"https://www.openstreetmap.org/{raw['type']}/{identity}",
        'coordinate_source':'OSM_NODE' if raw['type']=='node' else 'OSM_GEOMETRY_CENTER',
        'listing_type':'EXTERNAL_PUBLIC','booking_enabled':False,'commons_reference':ref if ref.startswith('File:') else ''}


class PlainHTML(HTMLParser):
    def __init__(self):
        super().__init__();self.parts=[]
    def handle_data(self,data):
        self.parts.append(data)


def plain(value):
    parser = PlainHTML();parser.feed(text(value,3000));return ' '.join(' '.join(parser.parts).split())[:250]


def commons_photos(rows):
    titles = list(dict.fromkeys(row['commons_reference'] for row in rows if row['commons_reference']))[:20]
    if not titles:
        return
    try:
        data = fetch_json('https://commons.wikimedia.org/w/api.php',params={'action':'query','format':'json',
            'titles':'|'.join(titles),'prop':'imageinfo','iiprop':'url|mime|extmetadata','iiurlwidth':640},timeout=8)
    except DiscoveryError:
        return  # An image outage never invents a photo or loses valid place results.
    query = data.get('query')
    pages = query.get('pages',{}) if isinstance(query,dict) else {}
    if not isinstance(pages,dict):
        return
    for page in pages.values():
        if not isinstance(page,dict) or not isinstance(page.get('imageinfo'),list) or not page['imageinfo']:
            continue
        info = page['imageinfo'][0]
        if not isinstance(info,dict):
            continue
        metadata = info.get('extmetadata',{})
        if not isinstance(metadata,dict):
            continue
        def metadata_value(key):
            item = metadata.get(key)
            return text(item.get('value'),3000) if isinstance(item,dict) else ''
        license_name = plain(metadata_value('LicenseShortName'))
        license_url = metadata_value('LicenseUrl')
        if license_url.startswith('//'):
            license_url = 'https:'+license_url
        image_url = text(info.get('thumburl') or info.get('url'),3000)
        artist = plain(metadata_value('Artist'))
        title = text(page.get('title'),240)
        if (info.get('mime') not in {'image/jpeg','image/png','image/webp'} or not artist
            or re.search(r'\b(logo|icon|seal|map|diagram)\b',title,re.I)
            or not (license_name.startswith(('CC BY ','CC BY-SA ')) or license_name in {'CC0','Public domain','CC0 1.0'})
            or urlparse(image_url).scheme!='https' or urlparse(image_url).hostname!='upload.wikimedia.org'
            or urlparse(license_url).scheme!='https' or urlparse(license_url).hostname not in {'creativecommons.org','www.creativecommons.org'}):
            continue
        for row in rows:
            if row['commons_reference'].replace('_',' ') == title.replace('_',' '):
                row['photo'] = {'url':image_url,'author':artist,'license':license_name,'license_url':license_url,
                    'source_url':'https://commons.wikimedia.org/wiki/'+quote(title,safe=':'),'reference':title}


def discover(location,latitude,longitude):
    if not point(latitude,longitude) or not (6<=latitude<=38 and 68<=longitude<=98):
        raise DiscoveryError('INVALID_LOCATION',400)
    key = 'search-v2-'+sha256(f'{latitude:.6f},{longitude:.6f},{radius()}'.encode()).hexdigest()
    hit = cached(key,21600)
    if hit is not None:
        return {**hit,'cached':True}
    failed = cached('failed-'+key,60)
    if failed:
        raise DiscoveryError(failed['code'],failed['status'])
    with provider_lock():
        # A global file lock coalesces identical misses and bounds quota across workers.
        hit = cached(key,21600)
        if hit is not None:
            return {**hit,'cached':True}
        budget_state = cached('budget',604800) or {}
        if budget_state.get('cooldown',0)>time.time():
            raise DiscoveryError('RATE_LIMITED',429)
        if budget_state.get('day')==datetime.now(timezone.utc).strftime('%Y%m%d') and budget_state.get('count',0)>=max(1,min(40,settings.HOSPITAL_DISCOVERY_DAILY_BUDGET)):
            raise DiscoveryError('DAILY_LIMIT',429)
        center = {'latitude':latitude,'longitude':longitude}
        try:
            raw = overpass(center)
        except DiscoveryError as error:
            store('failed-'+key,{'code':error.code,'status':error.status})
            raise
        unique = {}
        for item in raw['elements']:
            row = normalize_place(item,(center['latitude'],center['longitude']))
            if row:
                unique[row['place_id']] = row
        rows = sorted(unique.values(),key=lambda x:(x['distance_km'],x['name']))[:60]
        commons_photos(rows)
        for row in rows:
            row.pop('commons_reference',None)
        metadata = raw.get('osm3s')
        data = {'location':center,'provider':'openstreetmap_overpass','count':len(rows),'results':rows,
                'source_host':raw.get('_source_host'),
                'data_as_of':text(metadata.get('timestamp_osm_base'),64) if isinstance(metadata,dict) else '',
                'truncated':len(raw['elements'])>=200 or len(unique)>60,'cached':False,
                'fetched_at':datetime.now(timezone.utc).isoformat(),'attribution':ATTRIBUTION,
                'notice':'Public OpenStreetMap listings. Not verified by VedAmrit; booking is unavailable.'}
        store(key,data)
        return data
