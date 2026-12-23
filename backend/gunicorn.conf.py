"""Production server settings: `gunicorn -c gunicorn.conf.py config.wsgi`."""

bind = "127.0.0.1:8000"
workers = 3
timeout = 30
accesslog = "-"
# %(U)s is the path WITHOUT the query string, so OAuth codes never reach access logs.
access_log_format = '%(h)s "%(m)s %(U)s" %(s)s %(b)s %(L)ss'
forwarded_allow_ips = "127.0.0.1"
