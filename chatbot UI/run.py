from server.app import app
from server.website import Website
from server.backend import Backend_Api
from json import load
import socket
from cryptography import x509
from cryptography.x509.oid import NameOID
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.backends import default_backend
import datetime
import os

def generate_self_signed_cert():
    """Generate self-signed SSL certificate using cryptography package"""
    # Generate private key
    private_key = rsa.generate_private_key(
        public_exponent=65537,
        key_size=2048,
        backend=default_backend()
    )

    # Create self-signed certificate
    subject = issuer = x509.Name([
        x509.NameAttribute(NameOID.COUNTRY_NAME, "US"),
        x509.NameAttribute(NameOID.STATE_OR_PROVINCE_NAME, "California"),
        x509.NameAttribute(NameOID.LOCALITY_NAME, "San Francisco"),
        x509.NameAttribute(NameOID.ORGANIZATION_NAME, "My Local Dev"),
        x509.NameAttribute(NameOID.COMMON_NAME, "localhost"),
    ])

    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(private_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(datetime.datetime.utcnow())
        .not_valid_after(datetime.datetime.utcnow() + datetime.timedelta(days=365))
        .add_extension(
            x509.SubjectAlternativeName([x509.DNSName("localhost")]),
            critical=False,
        )
        .sign(private_key, hashes.SHA256(), default_backend())
    )

    # Write certificate and key to files
    cert_pem = cert.public_bytes(serialization.Encoding.PEM)
    key_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.TraditionalOpenSSL,
        encryption_algorithm=serialization.NoEncryption(),
    )

    return cert_pem, key_pem

if __name__ == '__main__':
    config = load(open('config.json', 'r'))
    site_config = config['site_config']

    # Get local IP address automatically
    host_name = socket.gethostname()
    local_ip = socket.gethostbyname(host_name)
    print(f"Local IP Address: {local_ip}")

    # Generate or load SSL certificates
    cert_file = 'cert.pem'
    key_file = 'key.pem'
    
    if not os.path.exists(cert_file) or not os.path.exists(key_file):
        print("Generating new self-signed SSL certificates...")
        cert_pem, key_pem = generate_self_signed_cert()
        with open(cert_file, 'wb') as f:
            f.write(cert_pem)
        with open(key_file, 'wb') as f:
            f.write(key_pem)
    
    ssl_context = (cert_file, key_file)

    # Initialize website and backend
    site = Website(app)
    for route in site.routes:
        app.add_url_rule(
            route,
            view_func=site.routes[route]['function'],
            methods=site.routes[route]['methods'],
        )

    backend_api = Backend_Api(app, config)
    for route in backend_api.routes:
        app.add_url_rule(
            route,
            view_func=backend_api.routes[route]['function'],
            methods=backend_api.routes[route]['methods'],
        )

    print(f"Server running on: https://{local_ip}:{site_config['port']}")
    print("Note: You may need to accept the self-signed certificate warning in your browser")
    
    '''app.run(
        host=local_ip,
        port=site_config['port'],
        ssl_context=ssl_context,
        threaded=True,
        debug=site_config.get('debug', False)
    )'''

    app.run(host='0.0.0.0', port=1338, ssl_context='adhoc')  # Allows all network interfaces
   
    print(f"Server stopped on port {site_config['port']}")