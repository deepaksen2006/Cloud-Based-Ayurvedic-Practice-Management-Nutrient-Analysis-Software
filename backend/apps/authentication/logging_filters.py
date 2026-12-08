class PrivateRequestLogFilter:
    """Loadable before Django's application registry; retains no request data."""
    def filter(self,record):
        record.msg='request_event status=%s'
        record.args=(getattr(record,'status_code','unknown'),)
        record.exc_info=None;record.exc_text=None;record.stack_info=None
        return True
