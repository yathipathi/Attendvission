"""Create a local TLS identity for the Android pilot. No OS trust changes."""

from pathlib import Path
from datetime import datetime, timedelta, timezone
from ipaddress import IPv4Address
import sys
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID, ExtendedKeyUsageOID

base = Path(__file__).resolve().parent
private = base / "private"
cert = base / "android/res/raw/pilot_ca.pem"
cert.parent.mkdir(parents=True, exist_ok=True)
now = datetime.now(timezone.utc)
pem = serialization.Encoding.PEM


def savekey(key, path):
    path.write_bytes(
        key.private_bytes(
            pem, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
        )
    )


def builder(name, key, issuer, days, ca):
    return (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(issuer)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=5))
        .not_valid_after(now + timedelta(days=days))
        .add_extension(
            x509.BasicConstraints(ca=ca, path_length=0 if ca else None), True
        )
        .add_extension(
            x509.SubjectKeyIdentifier.from_public_key(key.public_key()), False
        )
        .add_extension(
            x509.KeyUsage(True, False, False, False, False, ca, ca, False, False), True
        )
    )


root = private / "nearby-ca.key"
if not root.exists():
    if cert.exists():
        raise SystemExit(
            "Original pilot key missing. Rebuild the APK for a new installation."
        )
    ca = ec.generate_private_key(ec.SECP256R1())
    savekey(ca, root)
    name = x509.Name(
        [x509.NameAttribute(NameOID.COMMON_NAME, "AttendVision Nearby local CA")]
    )
    cert.write_bytes(
        builder(name, ca, name, 1825, True).sign(ca, hashes.SHA256()).public_bytes(pem)
    )
if len(sys.argv) > 1:
    address = IPv4Address(sys.argv[1])
    if not address.is_private:
        raise SystemExit("Private address required")
    ca = serialization.load_pem_private_key(root.read_bytes(), None)
    authority = x509.load_pem_x509_certificate(cert.read_bytes())
    leaf = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, str(address))])
    server = (
        builder(name, leaf, authority.subject, 180, False)
        .add_extension(
            x509.AuthorityKeyIdentifier.from_issuer_public_key(ca.public_key()), False
        )
        .add_extension(
            x509.SubjectAlternativeName(
                [x509.IPAddress(address), x509.IPAddress(IPv4Address("127.0.0.1"))]
            ),
            False,
        )
        .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), False)
        .sign(ca, hashes.SHA256())
    )
    savekey(leaf, private / "nearby-tls.key")
    (private / "nearby-tls.pem").write_bytes(server.public_bytes(pem))
