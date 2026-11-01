import re
from django.http import Http404, HttpResponse
from django.views.decorators.http import require_safe
from .hospital_photos import approved_photos


@require_safe
def hospital_photo(request,osm_type,osm_id,digest):
    if request.GET or osm_type not in {'node','way','relation'} or not 1<=osm_id<=2**63-1 or not re.fullmatch('[a-f0-9]{64}',digest):
        raise Http404
    checked = approved_photos({f'osm:{osm_type}:{osm_id}'}).get(f'osm:{osm_type}:{osm_id}')
    if not checked or checked.image.digest!=digest:
        raise Http404
    image = checked.image
    etag = f'"{digest}"'
    matched = request.headers.get('If-None-Match','') in {etag,'*'}
    response = HttpResponse(b'' if matched or request.method=='HEAD' else image.data,
                            status=304 if matched else 200,content_type=image.mime)
    response['ETag'] = etag
    response['Cache-Control'] = 'public, max-age=0, must-revalidate'
    response['X-Content-Type-Options'] = 'nosniff'
    response['Content-Security-Policy'] = "default-src 'none'"
    if not matched:
        response['Content-Length'] = str(len(image.data))
    return response
