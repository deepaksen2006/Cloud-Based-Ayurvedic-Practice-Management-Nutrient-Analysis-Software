from datetime import timedelta
from django.core.management.base import BaseCommand
from django.utils import timezone
from apps.authentication.models import AuthRateBucket


class Command(BaseCommand):
    help = 'Count expired authentication counters; --execute deletes only expired counters with a one-hour grace.'
    def add_arguments(self,parser):
        parser.add_argument('--execute',action='store_true')
    def handle(self,*args,**options):
        rows=AuthRateBucket.objects.filter(expires_at__lt=timezone.now()-timedelta(hours=1))
        count=rows.count()
        if options['execute']: rows.delete()
        self.stdout.write(f'Expired authentication counters: {count}; deleted: {bool(options["execute"])}')
