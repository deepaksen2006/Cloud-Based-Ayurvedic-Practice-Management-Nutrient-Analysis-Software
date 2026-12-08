from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import InvalidToken
from .sessions import claims,validate_session,invalid
from .models import AuthSession


class SessionJWTAuthentication(JWTAuthentication):
    def get_validated_token(self,raw_token):
        try:return super().get_validated_token(raw_token)
        except InvalidToken as exc:raise invalid() from exc

    def get_user(self,validated_token):
        uid,sid=claims(validated_token)
        user=self.user_model.objects.filter(pk=uid).first()
        if user is None:raise invalid()
        session=AuthSession.objects.filter(pk=sid,user_id=uid).first()
        validate_session(validated_token,user,session)
        return user
