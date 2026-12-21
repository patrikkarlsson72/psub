# PSUB4-B Windows bootstrap compatibility

The probes ran on 21 December 2026 on a fresh disposable QCOW2 overlay of the installer-test reference guest. The guest reported Windows 11 Enterprise Evaluation x64 build `26300.10251` and Windows PowerShell `5.1.26100.10248`, matching the Windows platform recorded for PSUB2-D. The VM booted with its own firmware variables and vTPM. A read-only ISO carried the probe from merged commit `74b391d1e013fa29aa328ec4963d20d160418dd9`, the pinned source archive and both official bootstrap packages. The approved PR #19 pins were used. [PSUB2-D build environment](PSUB2-D-RESULTS.md) · [PSUB4-B provenance and pins](PSUB4-B-BOOTSTRAP-REVIEW.md)

The NuGet route extracted the verified package locally. For the installer route, Windows validated the Python Software Foundation publisher and the pinned installer digest before setup. Silent x64 installation exited 0 in 17.4 seconds in a dedicated directory on the overlay, with pip enabled and launcher and PATH changes disabled. The two routes matched the reviewed candidate executable and DLL digests and used the same CPython 3.13.18 source archive SHA-256. [Candidate pins](../provisioning/bootstrap-3.14.11-candidate.json)

## Initial TLS failure and retry

Both first attempts completed extraction, helper startup and venv creation. The venvs reported pip 26.3. Both stopped at the Python HTTPS check with `CERTIFICATE_VERIFY_FAILED` and `unable to get local issuer certificate`, before dependency installation.

On the same guest, normal Windows certificate-validated requests reached python.org and PyPI. The Windows request for python.org reported the GlobalSign Atlas R3 DV TLS CA 2025 Q4 issuer, and the GlobalSign R3 root was present in the Windows stores afterward. A fresh Python process then completed verified HTTPS to both endpoints with its default context. Both complete probes were retried with their original inputs and unchanged certificate verification. The sequence is consistent with the guest's Windows trust state becoming available. The root store was inspected after the successful Windows request, so the exact initial trust-store state was not captured. [Python default certificate loading](https://docs.python.org/3.14/library/ssl.html#ssl.SSLContext.load_default_certs) · [Windows chain retrieval](https://learn.microsoft.com/en-us/windows-server/security/authority-information-access-retrieval)

| Route | Successful receipt | Result | Probe time |
|---|---|---|---:|
| NuGet x64 | `2604fa2b-9cdd-47b3-bb18-aed2e510c952` | 13 of 13 checks passed | 141.8 s |
| Python.org installer x64 | `f9ec4bc9-eff8-479e-bcbc-b40b7f55952a` | 13 of 13 checks passed | 135.6 s |

Both Sphinx dummy runs completed with zero warnings. Rediraffe skipped redirect generation for the dummy builder, as in the retained PSUB1-B2 probe. Native helper execution reached the documented `--help` entry points, and the dependency and venv checks passed. [PSUB1-B2 probe baseline](PSUB1-B2-RESULTS.md#bootstrap-compatibility-findings)

## Comparison with retained qualification

- Both venvs reported standard CPython 3.14.11 AMD64, OpenSSL 3.5.10 and pip 26.3. The PSUB2-D documentation venv used pip 26.2.2. OpenSSL 3.5.10 here belongs to the bootstrap, while the retained 3.13.18 installer runtime used OpenSSL 3.5.9. [PSUB2-D results](PSUB2-D-RESULTS.md)
- Both routes resolved the same 31 packages and versions through the requirements and setuptools compatibility step. Every package present in the probe matched the retained PSUB2-D documentation inventory. The full PSUB2-D HTML stage additionally installed `sphinx-lint==1.1.0` and its dependencies `polib==1.2.0` and `regex==2026.12.19`. Carry that expected difference into the hosted HTML comparison. Both probes reported Sphinx 8.2.3 and a clean `pip check`. [PSUB2-D HTML baseline](PSUB2-D-RESULTS.md)

The private evidence ZIP records all four receipts, per-probe logs and installer logs. Its SHA-256 matched on guest and host and the ZIP integrity check passed. SHA-256 is `f42581d1591fb26e9e95826ff266e9878564263aa6aaf4ff72d2c2e94831e831`. The reference guest stayed off, and its persistent definition and backing disk size and modification time matched the preflight records.

The [hosted qualification plan](PSUB4-B-HOSTED-QUALIFICATION.md) scopes the remaining work to the pinned NuGet pair, full HTML and build evidence, and focused installer upgrade checks. The qualified 3.14.10 pair remains active. These checks involved no target compilation, hosted dispatch or target activation.
