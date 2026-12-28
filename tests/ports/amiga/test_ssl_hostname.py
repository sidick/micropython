# Check that CERT_REQUIRED verifies the server's hostname, not just its
# certificate chain. Client and server run in this process and talk
# through in-memory buffers, so no network connection is made.
#
# Needs bsdsocket.library and AmiSSL (see test_ssl_smoke.py), and skips
# itself without them.

import binascii
import errno
import io
import ssl

# Self-signed certificate and key, valid until 2046, made with:
#   openssl req -x509 -newkey rsa:2048 -nodes -days 7300
#       -subj "/CN=MicroPython test"
#       -addext "subjectAltName=DNS:micropython.local,IP:127.0.0.1"
# The name has to be a subjectAltName: OpenSSL 4 ignores the CN, so
# tests/multi_net/rsa_cert.der won't do. load_cert_chain() needs RSA.
cert = binascii.a2b_base64(
    b"MIIDGjCCAgKgAwIBAgIUeZ/4PLK4xtIkv0b+97SXhynAPEcwDQYJKoZIhvcNAQELBQAwGzEZMBcG"
    b"A1UEAwwQTWljcm9QeXRob24gdGVzdDAeFw0yNjEyMjgwNzU5MzFaFw00NjEyMjMwNzU5MzFaMBsx"
    b"GTAXBgNVBAMMEE1pY3JvUHl0aG9uIHRlc3QwggEiMA0GCSqGSIb3DQEBAQUAA4IBDwAwggEKAoIB"
    b"AQChDHqx+cIs1//c41dqH6hjc/KCy8CC4KEKfMydhs/ZKaSCqz3/kSO6kQymwbcw9jfYRcMLdTa/"
    b"TAL1mTpVdfW8bP3RtxRfsK+6pGcYUVEBb54l4Ma9C+z2tulspOCPgNKy4ykMR5ypS1a0g/J0RHgY"
    b"jw4Azp7CxJpximWOpZNYhOE4dyCF2cPFsM/rhGEpiMa1evTLsd1TLZexNpcsiZileVJvGX46yK9c"
    b"5BLDPhX0ZoNkM7vHd1cWjJv0QzDGXD/pWH79fAxMSkBPZxErRiOZQ9uEVKu2n1HsmkzbfQDD+tRL"
    b"Rlink+99gUbpuYX1BMwUr+HqgYr209qrqeiEQ8p/AgMBAAGjVjBUMB0GA1UdDgQWBBQaDsOgR2SB"
    b"HsifXa6wdc49j9MP4TAPBgNVHRMBAf8EBTADAQH/MCIGA1UdEQQbMBmCEW1pY3JvcHl0aG9uLmxv"
    b"Y2FshwR/AAABMA0GCSqGSIb3DQEBCwUAA4IBAQBmbZNWEMv/zbAncIvhJrf1m778nyl0BXBWlpvI"
    b"qomEYmtUfCFZxjedZhqMvwD+ZSEkvgy9ckiRMlOhtOsxblQ4XlEI1VLqXraDhOQe8yPYT+h0xE9E"
    b"FjTukuXWetvC7q/8zSBWxMTcsuWZGP9Nkyxql03L00g069eyEw4qjfNnZq4IYUoPm7vX2asYnWLC"
    b"HqI9g7aHPdyomkn1FRwy6IRsHQxGX/PlOctqHzeQpca+HbPruvJrwBx0KzLOnOCQyWs7L+Cev5Qn"
    b"F2hN/924EUrCcy/TeQfOOlbC+bVrRARIaTQ/jmw91eLMNIJ2aTVDk4iQfqu7LVSC4mcmZ9oE80BN"
)
key = binascii.a2b_base64(
    b"MIIEpQIBAAKCAQEAoQx6sfnCLNf/3ONXah+oY3PygsvAguChCnzMnYbP2Smkgqs9/5EjupEMpsG3"
    b"MPY32EXDC3U2v0wC9Zk6VXX1vGz90bcUX7CvuqRnGFFRAW+eJeDGvQvs9rbpbKTgj4DSsuMpDEec"
    b"qUtWtIPydER4GI8OAM6ewsSacYpljqWTWIThOHcghdnDxbDP64RhKYjGtXr0y7HdUy2XsTaXLImY"
    b"pXlSbxl+OsivXOQSwz4V9GaDZDO7x3dXFoyb9EMwxlw/6Vh+/XwMTEpAT2cRK0YjmUPbhFSrtp9R"
    b"7JpM230Aw/rUS0ZYp5PvfYFG6bmF9QTMFK/h6oGK9tPaq6nohEPKfwIDAQABAoIBABWF2+3mIY+p"
    b"rE2ial/J7FCiQcI+JbO3/n2u0Q+qYSO2H4DBDu+VP4+i6+xrTiayeSMjq53f49mr+GdHO5cJRTaR"
    b"4FgDHittqwaICykiUO+esaWBRT4lll0gc9CrtkEnZ8E1f5pfBa5QXb2RNrlYHy61C5uLAYepC7Tp"
    b"2Im4UhlNroa67WFkNMbbMd1zvW0/sWJkzPtzxcfFie4ptrvIAl+8fYky7SCDcVlZZ21/AxT7Iemh"
    b"ElBDUDvXEOXdzgM0QgagnDAkzm/q0GuUaX+I2Onfk8+TgYZhHpKwdipCs3XoPz/rf/cX3GxiTeKu"
    b"E7sPZb2zVlMLzYZShph4XYFE8NUCgYEA166DQhAoiAY2J9jO3U9eoVNP2qS0q1xfDh71sRBop01Z"
    b"+vgHER1T5Gz3d3epweP10XfEVjprZa53I9FmqzRqeq614TL4g3JKIMBOzbdLboGTllmS3jgejBnZ"
    b"KNYFVXHVzIOMCmb//pRLwnYdgmJMAFwPwG2BEV9CaWRNXJkQAnMCgYEAvyd/NrxhKARI0Kck6MtE"
    b"4u3rk7yLjAf75P4w6eyjtSexwU++7L6BLNSSx1EPwlRzAdeJfCoLkCh1b1cd0oO3e0ieAO10+e5Z"
    b"2H4LccR+kwyYtNh4BsGyGP/PP3IwDWUQbySNDF4xEwdDoIL8HuXjdgFJMG12itzS/Yh0gBAEeMUC"
    b"gYEAn7EqpmNoXy6aMm6o29vEaRZSbcS9sJM4HjB2IZ/QnO78zIGQWe+pCdxUbjQ/kLvEak+PI3kl"
    b"w6eltvN4XRL2M9ff+tnOfyTEFfPNZSttwmhWal/wCnDqzTjmPQIZ+OXMMxzDN4CD0m7imRzzRHKb"
    b"azi+wO9TPRWXComlbgY2gFkCgYEAsPtat0z3D1vYJwd6DueUoh7yjFh3Q3Fo8X2/v/XPJLzZwUea"
    b"WAuSAfXW6B/PXXde/AeZTZKIHjK3eBzKicxWJxj24Zj5QyZBnUYmRnFNV8zD3jzF9EuGH8tJEU8h"
    b"2mUGMEFBLoBPI3UIUia0U885KFrMbsAKj0shNogOhTtPSJkCgYEAy0/gPNwAsfLCkNmy9R+w4+gS"
    b"42HifHVCa09ebi6YPAiy1yPHCFELxxQuUwgaAwm5Iy+pWq+DT/V/c/KGSEF2e+YA+6IZ/pFBPGFU"
    b"drGdAyo4so/yMmmCvmphrZlmMaQBBZHD3Z8B4rKJ3f/oC1DqBVkxpZWImbxGzMoQ2FrNbEM="
)

try:
    ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT).close()
except OSError as e:
    print("skipped:", e)
    print("OK")
    raise SystemExit


class Pipe(io.IOBase):
    def __init__(self, rx, tx):
        self.rx = rx
        self.tx = tx

    def readinto(self, buf):
        n = min(len(buf), len(self.rx))
        if n == 0:
            return None
        buf[:n] = self.rx[:n]
        self.rx[:] = self.rx[n:]
        return n

    def write(self, buf):
        self.tx.extend(buf)
        return len(buf)

    def ioctl(self, req, arg):
        return 0


# Return the data the client received, or the exception it got.
def connect(hostname, verify=ssl.CERT_REQUIRED):
    a, b = bytearray(), bytearray()
    server_ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server_ctx.load_cert_chain(cert, key)
    client_ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    client_ctx.verify_mode = verify
    client_ctx.load_verify_locations(cadata=cert)
    server = server_ctx.wrap_socket(Pipe(a, b), server_side=True, do_handshake_on_connect=False)
    client = client_ctx.wrap_socket(
        Pipe(b, a), server_hostname=hostname, do_handshake_on_connect=False
    )
    sent = False
    for _ in range(50):
        try:
            data = client.read(2)
            if data:
                return data
        except OSError as e:
            if e.errno != errno.EAGAIN:
                return e
        try:
            if not sent:
                sent = server.write(b"hi") == 2
        except OSError as e:
            if e.errno != errno.EAGAIN:
                raise
    raise AssertionError("handshake did not finish")


# The certificate is for micropython.local and 127.0.0.1.
assert connect("micropython.local") == b"hi"
assert connect("127.0.0.1") == b"hi"

r = connect("wrong.local")
assert isinstance(r, OSError) and "hostname mismatch" in str(r), r

r = connect("127.0.0.2")
assert isinstance(r, OSError) and "IP address mismatch" in str(r), r

# Without verification any name is accepted, or none.
assert connect("wrong.local", ssl.CERT_NONE) == b"hi"
assert connect(None, ssl.CERT_NONE) == b"hi"

# Verifying without a name to check is an error.
try:
    connect(None)
    assert False, "ValueError expected"
except ValueError as e:
    assert "server_hostname" in str(e), e

print("OK")
