import json
from django.core.management.base import BaseCommand, CommandError
from apps.medical_documents.services import reconcile
from apps.medical_documents.errors import DocumentError


class Command(BaseCommand):
    help = 'Dry-run reconciliation by default; permanent purge requires explicit approved policy/settings.'

    def add_arguments(self, parser):
        parser.add_argument('--execute',action='store_true')
        parser.add_argument('--limit',type=int,default=100)

    def handle(self, *args, **options):
        if not 1 <= options['limit'] <= 1000:
            raise CommandError('Limit must be 1–1000.')
        try:
            result = reconcile(execute=options['execute'],limit=options['limit'])
        except DocumentError as exc:
            raise CommandError(str(exc.detail)) from None
        self.stdout.write(json.dumps(result,sort_keys=True))
