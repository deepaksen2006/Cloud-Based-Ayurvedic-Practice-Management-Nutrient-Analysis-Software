from pathlib import Path
import hashlib,json,os,platform,secrets,socket,subprocess,sys,time
if not __debug__:
    raise RuntimeError('Release qualification refuses optimized Python: validation assertions must remain enabled.')
ROOT=Path(__file__).resolve().parents[2]
FLAGS=getattr(subprocess,'CREATE_NO_WINDOW',0)

def sha256(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def write_json(path,value):
    path=Path(path);temporary=path.with_suffix(path.suffix+'.tmp')
    temporary.write_text(json.dumps(value,indent=2),encoding='utf8');temporary.replace(path)

def clean_environment():
    # Do not inherit application credentials or Python import overlays.
    keep={'SYSTEMROOT','WINDIR','PATH','PATHEXT','COMSPEC','TEMP','TMP','USERPROFILE','HOME','LOCALAPPDATA','APPDATA',
        'PROGRAMDATA','PROGRAMFILES','PROGRAMFILES(X86)','SYSTEMDRIVE','PROCESSOR_ARCHITECTURE','NUMBER_OF_PROCESSORS',
        'JAVA_HOME','ANDROID_HOME','ANDROID_SDK_ROOT','GRADLE_USER_HOME','HF_HOME','HF_HUB_CACHE','HUGGINGFACE_HUB_CACHE'}
    env={key:value for key,value in os.environ.items() if key.upper() in keep}
    env.update(VEDAMRIT_SKIP_ENV_FILE='1',PYTHONDONTWRITEBYTECODE='1',PYTHONIOENCODING='utf-8',PYTHONUTF8='1',
        HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',HF_HUB_DISABLE_TELEMETRY='1',ANONYMIZED_TELEMETRY='False',
        PIP_CONFIG_FILE=os.devnull,UV_NO_CONFIG='1',UV_INDEX_URL='https://pypi.org/simple',
        OMP_NUM_THREADS='1',MKL_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',RAYON_NUM_THREADS='2')
    return env

def run(args,log,*,env=None,cwd=ROOT,timeout=1800):
    with Path(log).open('wb') as output:
        return subprocess.run(list(map(str,args)),cwd=cwd,env=env or clean_environment(),stdout=output,
            stderr=subprocess.STDOUT,timeout=timeout,creationflags=FLAGS).returncode

def owned_output(path):
    path=Path(path).resolve()
    if path.parent!=ROOT/'build' or not path.name.startswith('phase7-'):
        raise ValueError('Output must be an owned build/phase7-* directory.')
    path.mkdir(exist_ok=True);return path

class DisposablePostgres:
    """Own a fresh cluster, random role/password, random loopback port and DB.

    No DATABASE_URL/configured .env is read. No reuse, DROP of foreign databases,
    or migration command with inherited application settings is possible here.
    """
    def __init__(self,out,pg_bin):
        self.out=owned_output(out);self.bin=Path(pg_bin).resolve();self.started=False
        self.data=self.out/'postgres-data';self.marker=secrets.token_hex(8)
    def __enter__(self):
        if self.data.exists():raise ValueError('Refuse to reuse a PostgreSQL data directory.')
        suffix='.exe' if os.name=='nt' else ''
        self.ctl=self.bin/('pg_ctl'+suffix);initdb=self.bin/('initdb'+suffix)
        version=subprocess.run([self.ctl,'--version'],capture_output=True,text=True,check=True,creationflags=FLAGS).stdout.strip()
        self.version=version
        if ' 18.' not in version:raise ValueError('This release qualification requires PostgreSQL 18.')
        with socket.socket() as probe:probe.bind(('127.0.0.1',0));self.port=probe.getsockname()[1]
        assert self.port!=5432
        self.password=secrets.token_urlsafe(40);passwordfile=self.out/'init-password.private.tmp'
        passwordfile.write_text(self.password+'\n',encoding='utf8')
        try:
            assert run([initdb,'-D',self.data,'-U','release_test','--pwfile='+str(passwordfile),'--auth-host=scram-sha-256',
                '--auth-local=scram-sha-256','--encoding=UTF8','--no-locale'],self.out/'postgres-init.log')==0
        finally:passwordfile.unlink(missing_ok=True)
        try:
            assert run([self.ctl,'-D',self.data,'-l',self.out/'postgres.log','-w','start','-o',
                f'-h 127.0.0.1 -p {self.port} -c log_statement=none'],self.out/'postgres-start.log')==0
            self.started=True
            self.database='phase7_'+self.marker
            # CREATE DATABASE only on the just-created cluster.
            import psycopg2
            from psycopg2 import sql
            connection=psycopg2.connect(host='127.0.0.1',port=self.port,dbname='postgres',user='release_test',password=self.password)
            connection.autocommit=True
            with connection.cursor() as cursor:cursor.execute(sql.SQL('CREATE DATABASE {}').format(sql.Identifier(self.database)))
            connection.close()
            self.env=clean_environment()
            self.env.update(POSTGRES_HOST='127.0.0.1',POSTGRES_PORT=str(self.port),POSTGRES_DB=self.database,POSTGRES_USER='release_test',
                POSTGRES_PASSWORD=self.password,DJANGO_DATABASE_ENGINE='postgresql',DJANGO_SECRET_KEY=secrets.token_urlsafe(50),
                JWT_SIGNING_KEY=secrets.token_urlsafe(50),AUTH_RATE_LIMIT_KEY=secrets.token_urlsafe(40),
                PHASE7_ROOT=str(self.out),PHASE1_ROOT=str(self.out),MEDDOC_ISOLATED_ROOT=str(self.out),
                PHASE1_VOICE_URL='http://127.0.0.1:1',PHASE1_VOICE_TOKEN=secrets.token_urlsafe(40),PHASE1_CONTEXT_KEY=secrets.token_urlsafe(40),
                PYTHONPATH=os.pathsep.join(map(str,[ROOT,ROOT/'scripts',ROOT/'backend',ROOT/'backend/agent_engine/tests'])))
            write_json(self.out/'postgres-owned.json',{'database':self.database,'port':self.port,'version':version,'configured_database_accessed':False,'stopped':False})
            return self
        except BaseException:
            self.__exit__(*sys.exc_info());raise
    def __exit__(self,*args):
        if self.started:
            code=run([self.ctl,'-D',self.data,'-w','stop','-m','fast'],self.out/'postgres-stop.log')
            write_json(self.out/'postgres-owned.json',{'database':getattr(self,'database','initializing'),'port':self.port,
                'version':self.version,'configured_database_accessed':False,'stopped':code==0,'stop_exit':code})
            if code:raise RuntimeError('Owned PostgreSQL did not stop.')
