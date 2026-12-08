"""Production WSGI entry point; does not migrate, collect assets, or read .env."""
import os
import signal

def main():
    if os.getenv('DJANGO_SETTINGS_MODULE')!='vedaahar_backend.release_settings':
        raise RuntimeError('Select the reviewed release profile explicitly.')
    if os.getenv('VEDAMRIT_SKIP_ENV_FILE')!='1':
        raise RuntimeError('Supply release configuration explicitly; .env loading must be disabled.')
    if os.name!='nt':os.umask(0o077)
    from vedaahar_backend.wsgi import application
    from waitress import serve
    host=os.getenv('VEDAMRIT_BIND_HOST','127.0.0.1')
    if host not in ('127.0.0.1','::1'):
        raise RuntimeError('This qualified profile binds to loopback behind a local HTTPS proxy.')
    port=int(os.getenv('VEDAMRIT_BIND_PORT','8000'))
    if not 1024<=port<=65535:raise RuntimeError('Use an unprivileged application port.')
    def stop(signum,frame):raise KeyboardInterrupt()
    signal.signal(signal.SIGTERM,stop)
    if hasattr(signal,'SIGBREAK'):signal.signal(signal.SIGBREAK,stop)
    # Keep the socket peer and forwarding headers intact for Django's validated
    # middleware. Waitress must not translate a claimed scheme/identity first.
    serve(application,host=host,port=port,threads=4,ident='VedAmrit',trusted_proxy=None,
        clear_untrusted_proxy_headers=False,expose_tracebacks=False,max_request_body_size=11*1024*1024,
        channel_timeout=60,connection_limit=100)

if __name__=='__main__':main()
