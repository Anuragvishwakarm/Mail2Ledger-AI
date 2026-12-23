from rest_framework.throttling import UserRateThrottle


class DocumentImportThrottle(UserRateThrottle):
    scope = "documents_import"


class DocumentExportThrottle(UserRateThrottle):
    scope = "documents_export"


class AutoImportRunThrottle(UserRateThrottle):
    scope = "documents_auto_import"
