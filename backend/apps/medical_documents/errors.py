from rest_framework.exceptions import APIException


class DocumentError(APIException):
    def __init__(self, code, message, status=400):
        self.status_code = status
        self.document_code = code
        super().__init__(message, code)
