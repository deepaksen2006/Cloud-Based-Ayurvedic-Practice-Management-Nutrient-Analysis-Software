import json
import time

from django.core.management.base import BaseCommand, CommandError
from django.db import close_old_connections

from apps.medical_documents.errors import DocumentError
from apps.medical_documents.ocr_client import OCRFailure, configuration
from apps.medical_documents.processing import process_one, require_postgresql
from apps.medical_documents.storage import private_root


class Command(BaseCommand):
    help = 'Run the separately supervised private OCR worker; never started by upload requests.'

    def add_arguments(self, parser):
        parser.add_argument('--once', action='store_true', help='Recover leases and process at most one eligible document.')
        parser.add_argument('--poll-interval', type=float, default=2)

    def handle(self, *args, **options):
        if not 0.1 <= options['poll_interval'] <= 60:
            raise CommandError('Poll interval must be 0.1–60 seconds.')
        try:
            configuration()
            require_postgresql()
            private_root()
            while True:
                close_old_connections()
                result = process_one()
                if result['claimed'] or options['once']:
                    self.stdout.write(json.dumps(result, sort_keys=True))
                if options['once']:
                    break
                if not result['claimed']:
                    time.sleep(options['poll_interval'])
        except (OCRFailure, DocumentError) as exc:
            raise CommandError(str(exc)) from None
        except Exception:
            # Driver/SQL/OS exception text can contain extracted JSON or paths.
            # Exit for supervisor restart; an unfinished claim recovers by lease.
            raise CommandError('Worker iteration failed; restart safely and recover expired leases.') from None
        except KeyboardInterrupt:
            self.stdout.write('Worker stopped; interrupted leases recover after expiry.')
        finally:
            close_old_connections()
