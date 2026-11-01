"""Read-only local-file checks, not photo approval and not hospital identity verification."""
import json
from django.core.management.base import BaseCommand,CommandError
from apps.community_care.hospital_photos import read_manifest,check_photo


class Command(BaseCommand):
    help = 'Validate local OSM photo mappings/files/rights/review; never approve or edit records.'
    requires_system_checks = []
    requires_migrations_checks = False

    def add_arguments(self,parser):
        parser.add_argument('--example',action='store_true',help='Inspect the draft example instead of the active manifest.')
        parser.add_argument('--strict',action='store_true',help='Fail unless every entry is approved and valid.')

    def handle(self,*args,**options):
        entries,errors = read_manifest(example=options['example'])
        results = [check_photo(entry,inspect_pending=True) for entry in entries]
        report = {'manifest_errors':errors,'approved_count':sum(r.approved for r in results),'entries':[
            {'identity':r.identity,'approved':r.approved,'errors':r.errors,'candidate_file_sha256':r.file_sha256,
             'width':r.image.width if r.image else None,'height':r.image.height if r.image else None} for r in results]}
        self.stdout.write(json.dumps(report,indent=2))
        if (errors and errors!=['MANIFEST_MISSING']) or (options['strict'] and (errors or not results or any(not r.approved for r in results))):
            raise CommandError('Photo validation incomplete. No entries were approved or changed.')
