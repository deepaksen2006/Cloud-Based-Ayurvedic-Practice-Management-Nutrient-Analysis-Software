import unicodedata
import math
from django.views.decorators.cache import never_cache
from django.utils.decorators import method_decorator
from rest_framework import permissions, serializers
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView
from . import discovery
from .hospital_photos import attach_local_photos
from .serializers import StrictInput


class SearchThrottle(AnonRateThrottle):
    scope = 'hospital_discovery'
    rate = '6/min'


class Query(StrictInput, serializers.Serializer):
    location = serializers.CharField(min_length=2,max_length=120)
    latitude = serializers.FloatField(min_value=6,max_value=38)
    longitude = serializers.FloatField(min_value=68,max_value=98)

    def validate(self,values):
        if not math.isfinite(values['latitude']) or not math.isfinite(values['longitude']):
            raise serializers.ValidationError('Use finite location coordinates.')
        return values

    def validate_location(self,value):
        if any(unicodedata.category(c).startswith('C') for c in value) or not any(c.isalpha() for c in value):
            raise serializers.ValidationError('Enter a city or location.')
        return value


@method_decorator(never_cache,name='dispatch')
class HospitalDiscoveryView(APIView):
    authentication_classes = []
    permission_classes = [permissions.AllowAny]
    throttle_classes = [SearchThrottle]

    def get(self,request):
        if any(len(request.query_params.getlist(k)) != 1 for k in request.query_params):
            return Response({'code':'INVALID_LOCATION','detail':'Supply one location.'},status=400)
        query = Query(data=request.query_params.dict())
        query.is_valid(raise_exception=True)
        try:
            return Response(attach_local_photos(discovery.discover(**query.validated_data)))
        except discovery.DiscoveryError as error:
            return Response({'code':error.code,'detail':'Hospital search could not be completed.'},status=error.status)
        except OSError:
            return Response({'code':'SERVICE_UNAVAILABLE','detail':'Hospital search could not be completed.'},status=503)
        except (ValueError,TypeError,AttributeError,KeyError):
            return Response({'code':'INVALID_PROVIDER_RESPONSE','detail':'Hospital search could not be completed.'},status=502)


