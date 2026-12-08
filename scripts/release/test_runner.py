import json,os
from pathlib import Path
from django.test.runner import DiscoverRunner

class JSONRunner(DiscoverRunner):
    def run_suite(self,suite,**kwargs):
        result=super().run_suite(suite,**kwargs)
        value={'tests':result.testsRun,'failures':len(result.failures),'errors':len(result.errors),'skipped':len(result.skipped),
            'passed':result.testsRun-len(result.failures)-len(result.errors)-len(result.skipped),
            'failure_ids':[test.id() for test,_ in result.failures],'error_ids':[test.id() for test,_ in result.errors],
            'skip_reasons':[{'id':test.id(),'reason':reason} for test,reason in result.skipped]}
        (Path(os.environ['PHASE7_ROOT'])/'django-tests.json').write_text(json.dumps(value,indent=2),encoding='utf8')
        return result
