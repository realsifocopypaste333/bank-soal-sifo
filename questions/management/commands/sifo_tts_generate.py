from django.core.management.base import BaseCommand, CommandError
from questions.models import ListeningPassage
from questions.listening_tts import ListeningTTSError, generate_passage_audio

class Command(BaseCommand):
    help = "Generate real offline neural audio for a listening passage using local Piper voice models."
    def add_arguments(self, parser):
        parser.add_argument("passage_id", type=int)
    def handle(self, *args, **options):
        try:
            passage = ListeningPassage.objects.get(pk=options["passage_id"])
            result = generate_passage_audio(passage)
        except ListeningPassage.DoesNotExist as exc:
            raise CommandError("Listening passage not found.") from exc
        except (ListeningTTSError, OSError, ValueError) as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(self.style.SUCCESS(str(result)))
