"""Clean Android builds in a separate workspace. Never publish or install an APK."""
from pathlib import Path
import argparse,ctypes,json,os,re,shutil,subprocess
import xml.etree.ElementTree as ET
from .common import ROOT,owned_output,clean_environment,run,write_json,sha256

def workspace(out):
    work=out/'android-workspace'
    if work.exists():raise ValueError('Use a fresh Android output directory.')
    work.mkdir()
    for name in ['app/src','gradle']:shutil.copytree(ROOT/name,work/name)
    # JVM contract fixtures are the versioned public Hindi catalog, not a
    # configured backend environment or medical records.
    shutil.copytree(ROOT/'backend/apps/voice_gateway/data',work/'backend/apps/voice_gateway/data')
    for name in ['app/build.gradle.kts','app/proguard-rules.pro','app/gradle.lockfile','build.gradle.kts','settings.gradle.kts','gradle.properties','gradlew','gradlew.bat']:
        shutil.copy2(ROOT/name,work/name)
    if (ROOT/'settings-gradle.lockfile').exists():shutil.copy2(ROOT/'settings-gradle.lockfile',work/'settings-gradle.lockfile')
    sdk=os.getenv('ANDROID_HOME') or os.getenv('ANDROID_SDK_ROOT') or str(Path(os.environ['LOCALAPPDATA'])/'Android/Sdk')
    if not (Path(sdk)/'platforms/android-36/android.jar').is_file():raise ValueError('Android platform 36 is required.')
    (work/'local.properties').write_text('sdk.dir='+sdk.replace('\\','/')+'\n',encoding='utf8')
    return work

def java_identity():
    if not os.getenv('JAVA_HOME'):
        raise ValueError('Set JAVA_HOME to the qualified security-patched Microsoft JDK.')
    java=subprocess.run([str(Path(os.environ['JAVA_HOME'])/'bin/java.exe'),'-version'],capture_output=True,text=True,check=True,
        env=clean_environment(),timeout=15)
    expected=json.loads((ROOT/'release/toolchains.json').read_text())['java_patch']
    if not re.search(r'version "'+re.escape(expected)+r'"',java.stderr) or 'Microsoft' not in java.stderr:
        raise ValueError('Use the exact security-patched Microsoft JDK recorded in release/toolchains.json.')
    return java.stderr.strip()

def memory_status():
    if os.name!='nt':raise ValueError('Release Android qualification requires Windows x64.')
    class Status(ctypes.Structure):
        _fields_=[('length',ctypes.c_ulong),('load',ctypes.c_ulong),
            *[(name,ctypes.c_ulonglong) for name in ('total_ram','free_ram','total_commit','free_commit','total_virtual','free_virtual','extended')]]
    state=Status();state.length=ctypes.sizeof(state)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(state)):
        raise OSError('Cannot establish available qualification memory.')
    return {'free_ram_bytes':state.free_ram,'free_commit_bytes':state.free_commit,'total_ram_bytes':state.total_ram}

def require_gradle_memory(out,tag):
    status=memory_status();status['required_free_bytes']=8*1024**3
    status['sufficient']=min(status['free_ram_bytes'],status['free_commit_bytes'])>=status['required_free_bytes']
    write_json(Path(out)/(tag+'-memory.json'),status)
    if not status['sufficient']:
        raise RuntimeError('Insufficient stable memory for Gradle qualification: require 8 GiB free RAM and available commit; no build was started.')
    return status

def gradle(work,out,tasks,*,test_root=None,offline=False,tag='android',test_signing=None):
    require_gradle_memory(out,tag)
    java_identity()
    env=clean_environment()
    # A fresh validation workspace gets a fresh dependency/tool distribution
    # cache; integration/signing reuse only this same verified owned cache.
    env['GRADLE_USER_HOME']=str(Path(work).resolve().parent/'gradle-home')
    if test_signing:
        allowed={'VEDAMRIT_SIGNING_STORE','VEDAMRIT_SIGNING_STORE_PASSWORD','VEDAMRIT_SIGNING_ALIAS','VEDAMRIT_SIGNING_KEY_PASSWORD'}
        if set(test_signing)!=allowed:raise ValueError('Unexpected signing environment.')
        env.update(test_signing)
    if test_root:env['VEDAMRIT_TEST_ROOT']=str(Path(test_root).resolve())
    # The preserved Windows crash is in gradle-fileevents.dll. Qualification
    # does not need incremental filesystem watching; avoid that native path.
    args=[work/'gradlew.bat','--no-daemon','--no-watch-fs','--max-workers=1','--no-build-cache','--no-configuration-cache','--dependency-verification=strict',
        '-Dorg.gradle.jvmargs=-Xmx1536m -XX:+UseSerialGC -XX:ActiveProcessorCount=2 -Dfile.encoding=UTF-8','-Pkotlin.compiler.execution.strategy=in-process',
        '-Pandroid.builder.sdkDownload=false','-PagenticReleaseApiBaseUrl=https://release.vedamrit.test/']
    if offline:args.append('--offline')
    return run([*args,*tasks],out/(tag+'.log'),env=env,cwd=work,timeout=3600)

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--out',required=True);parser.add_argument('--offline',action='store_true')
    parser.add_argument('--build-only',action='store_true',help='Reproduce the two clean release builds without rerunning historical unit tests; leaves the test gate unqualified.')
    args=parser.parse_args();out=owned_output(args.out)
    write_json(out/'java.json',{'version':java_identity()})
    require_gradle_memory(out,'android-preflight')
    work=workspace(out)
    tasks=['clean',':app:assembleRelease',*([] if args.build_only else [':app:testDebugUnitTest']),':app:writeReleaseDependencyInventory']
    code=gradle(work,out,tasks,offline=args.offline,tag='android-clean')
    result={'clean_build_exit':code,'published':False,'installed':False,'production_signed':False,'unit_tests_requested':not args.build_only}
    if code==0:
        if not args.build_only:
            xmls=list((work/'app/build/test-results/testDebugUnitTest').glob('TEST-*.xml'))
            destination=out/'debug-test-xml';destination.mkdir()
            for path in xmls:shutil.copy2(path,destination/path.name)
            rows=[ET.parse(path).getroot() for path in xmls]
            counts={key:sum(int(row.get(key,0)) for row in rows) for key in ['tests','failures','errors','skipped']}
            counts['passed']=counts['tests']-counts['failures']-counts['errors']-counts['skipped'];write_json(out/'debug-tests.json',counts)
            if counts['tests']<=0 or counts['passed']!=counts['tests']:
                result['test_evidence_valid']=False;write_json(out/'android-build.json',result);return 1
        apk=work/'app/build/outputs/apk/release/app-release-unsigned.apk'
        shutil.copy2(apk,out/'release-validation-unsigned.apk');result['unsigned_sha256']=sha256(apk)
        shutil.copy2(work/'app/build/release-evidence/maven-components.tsv',out/'maven-components.tsv')
        second=gradle(work,out,['clean',':app:assembleRelease'],offline=args.offline,tag='android-rebuild')
        result['rebuild_exit']=second
        if second==0:result['repeat_unsigned_sha256']=sha256(apk);result['byte_identical_unsigned']=sha256(apk)==result['unsigned_sha256']
    write_json(out/'android-build.json',result)
    return 0 if code==0 and result.get('rebuild_exit')==0 and result.get('byte_identical_unsigned') else 1

if __name__=='__main__':raise SystemExit(main())
