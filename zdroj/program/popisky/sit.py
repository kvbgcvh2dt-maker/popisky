"""Bezpečné síťové spojení: jen https, ověřený certifikát (certifi), přesměrování jen na povolené servery."""
import ssl
import urllib.error
import urllib.parse
import urllib.request


def ssl_kontext():
    k = ssl.create_default_context()
    try:
        import certifi                      # aktuální seznam certifikačních autorit (na macOS spolehlivější)
        k.load_verify_locations(certifi.where())
    except Exception:
        pass
    k.minimum_version = ssl.TLSVersion.TLSv1_2
    return k


class _Presmerovani(urllib.request.HTTPRedirectHandler):
    def __init__(self, povolene_hosty):
        super().__init__()
        self.povolene = {h.lower() for h in povolene_hosty} if povolene_hosty else None

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        u = urllib.parse.urlparse(newurl)
        if u.scheme != "https" or (self.povolene is not None and (u.hostname or "").lower() not in self.povolene):
            raise urllib.error.HTTPError(newurl, 403, "nepovolené přesměrování", headers, fp)
        novy = super().redirect_request(req, fp, code, msg, headers, newurl)
        if novy is not None and (urllib.parse.urlparse(req.full_url).hostname or "").lower() != (u.hostname or "").lower():
            novy.remove_header("Authorization")       # přístupový klíč nikdy na jiný server
        return novy


def otevri(req, timeout=60, povolene_hosty=None):
    url = req.full_url if isinstance(req, urllib.request.Request) else req
    if urllib.parse.urlparse(url).scheme != "https":
        raise ValueError("jen https")
    opener = urllib.request.build_opener(urllib.request.HTTPSHandler(context=ssl_kontext()),
                                         _Presmerovani(povolene_hosty))
    return opener.open(req, timeout=timeout)
