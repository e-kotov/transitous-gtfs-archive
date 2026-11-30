# Transitous GTFS Archive

# Transitous rejects generic client user agents (python-requests, urllib, ...)
# and asks clients to identify themselves: https://transitous.org/api/
USER_AGENT = "transitous-gtfs-archive (+https://github.com/e-kotov/transitous-gtfs-archive)"
HTTP_HEADERS = {"User-Agent": USER_AGENT}
