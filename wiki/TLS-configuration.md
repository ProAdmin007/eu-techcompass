# TLS configuration

How [eu-techcompass.eu](https://eu-techcompass.eu/) encrypts connections, and why. Everything on this page can be observed from outside with any TLS scanner; it is documented so that changes are deliberate and reversible.

## Current policy (since 18 December 2026)

| Setting | Value |
|---|---|
| Protocols | TLS 1.3 and TLS 1.2. TLS 1.1 and older are refused. |
| TLS 1.3 | Default cipher suites (AES-GCM, ChaCha20-Poly1305). |
| TLS 1.2 cipher suites | AEAD only, with forward secrecy: ECDHE with AES-128-GCM, AES-256-GCM or ChaCha20-Poly1305. |
| Key exchange | Hybrid post-quantum **X25519MLKEM768** for clients that support it (current Chrome, Edge, Firefox and Safari), classic ECDHE otherwise. |
| Certificate | Let's Encrypt, RSA-4096 with SHA-256, renewed automatically. |
| HTTP | Redirects permanently to HTTPS; `www` redirects to the bare domain. |

This follows the [NCSC-NL ICT security guidelines for TLS](https://www.ncsc.nl/), version 2026-12: everything offered is rated "good" or "sufficient".

## What changed and why

An external scan rated two TLS 1.2 cipher suites as weak: `ECDHE-RSA-AES128-SHA` and `ECDHE-RSA-AES256-SHA` (CBC mode with HMAC-SHA1; NCSC: "insufficient" / "phase out"). Both were switched off. Post-quantum key exchange did not need a change: the scan could not detect it, but a direct test showed X25519MLKEM768 was already negotiated.

## Who is affected

Only clients that support TLS 1.2 without any AEAD cipher suite, all from about 2014 or earlier and without security updates for years:

- Internet Explorer 11 on Windows 7 and 8.1
- Safari 8 and older (iOS 8, OS X 10.10)
- Android 4.3 and older, Java 7

All current browsers, search engines and AI crawlers use the remaining suites.

## Deliberately not done

- **TLS 1.3 with post-quantum key exchange only.** That would lock out older but still common devices. Revisit when support is near-universal.
- **Post-quantum certificate.** Not yet available from public certificate authorities, so scans will keep reporting RSA, ECDHE and ECDSA as "not quantum-safe". This applies to almost every website today.

## Where it is configured

TLS is terminated by the Traefik reverse proxy on the server, not by nginx. The policy is a Traefik *dynamic configuration file* loaded with `--providers.file.filename`:

```yaml
tls:
  options:
    default:
      minVersion: VersionTLS12
      cipherSuites:
        - TLS_ECDHE_ECDSA_WITH_AES_128_GCM_SHA256
        - TLS_ECDHE_RSA_WITH_AES_128_GCM_SHA256
        - TLS_ECDHE_ECDSA_WITH_AES_256_GCM_SHA384
        - TLS_ECDHE_RSA_WITH_AES_256_GCM_SHA384
        - TLS_ECDHE_ECDSA_WITH_CHACHA20_POLY1305
        - TLS_ECDHE_RSA_WITH_CHACHA20_POLY1305
```

TLS 1.3 suites and key-exchange groups are left on Traefik's (Go's) defaults, which include X25519MLKEM768.

**Pitfall:** Traefik v3 ignores `traefik.tls.options.*` set as Docker labels. TLS options only take effect from a file (or another dynamic provider such as Kubernetes CRDs).

## How to check

With OpenSSL 3.5 or newer:

```sh
# Weak suites must fail ("Cipher is (NONE)")
openssl s_client -connect eu-techcompass.eu:443 -tls1_2 -cipher ECDHE-RSA-AES128-SHA </dev/null
# AEAD suites must work
openssl s_client -connect eu-techcompass.eu:443 -tls1_2 -cipher ECDHE-RSA-AES128-GCM-SHA256 </dev/null
# Post-quantum key exchange: expect "Negotiated TLS1.3 group: X25519MLKEM768"
openssl s_client -connect eu-techcompass.eu:443 -tls1_3 </dev/null | grep -i group
```

## Rolling back

Remove the file provider line and its volume from the Traefik compose file (a backup of the previous version is kept next to it) and recreate the Traefik container. Traefik restarts in a few seconds; SSH and the firewall are not involved.
