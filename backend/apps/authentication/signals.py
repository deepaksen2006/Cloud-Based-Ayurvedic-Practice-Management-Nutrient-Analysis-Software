from django.contrib.auth import get_user_model
from django.db.models.signals import pre_save, post_save
from django.dispatch import receiver


@receiver(pre_save,sender=get_user_model())
def prior_password(sender,instance,update_fields=None,**kwargs):
    if instance.pk:
        instance._session_prior_identity=sender.objects.filter(pk=instance.pk).values('password','is_active').first()


@receiver(post_save,sender=get_user_model())
def revoke_changed_password(sender,instance,created=False,update_fields=None,**kwargs):
    previous=instance.__dict__.pop('_session_prior_identity',None)
    if not created and previous is not None:
        from .sessions import revoke_all
        if (update_fields is None or 'password' in update_fields) and previous['password']!=instance.password:
            revoke_all(instance.pk,'PASSWORD_CHANGED')
        elif (update_fields is None or 'is_active' in update_fields) and previous['is_active'] and not instance.is_active:
            revoke_all(instance.pk,'ACCOUNT_DISABLED')
