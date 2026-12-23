from rest_framework.throttling import UserRateThrottle


class GmailConnectThrottle(UserRateThrottle):
    scope = "gmail_connect"


class GmailMessagesThrottle(UserRateThrottle):
    scope = "gmail_messages"
