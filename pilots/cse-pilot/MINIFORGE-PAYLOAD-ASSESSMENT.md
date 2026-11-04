# Miniforge Installer Certificate Assessment

Checked on November 4, 2026 for the CSE overlay update. The latest stable
upstream release at that check was
[26.9.4-1](https://github.com/conda-forge/miniforge/releases/tag/26.9.4-1).
Use the existing [overlay update procedure](templates/MINIFORGE-CERTIFICATE-UPDATE.md)
on each system, then inspect its actual installed prefix.

## The installer includes certificate packages

Spack's admitted Miniforge recipe runs the downloaded installer in batch mode.
It installs a bundled Conda base, including CA packages. Shell initialization
is a separate operation. The pinned
[constructor inputs](https://github.com/conda-forge/miniforge/blob/26.9.4-1/Miniforge3/construct.yaml)
request ca-certificates, certifi and pip explicitly and select Python 3.14.
Installing this distribution does not compile those packages from source.

The trust files belong to this installation. Updating the operating system's
trust store does not replace them. Existing Conda environments and custom CA
settings must be checked separately, as the
[Conda incident guidance](https://conda.org/blog/2026-10-21-emudhra-security-updates/)
explains.

## Static comparison of the two Linux x86_64 installers

Both official installers matched their recorded SHA-256. Their embedded package
archives were opened as data. Neither installer, its Python, Conda, Mamba nor
pip was executed. The CA files were checked offline using the maintenance
machine's OpenSSL 3.6.4 and the disclosure's downloaded certificate chains.

| Installer | ca-certificates | certifi | pip | Trusted chains per checked bundle |
|---|---|---|---|---|
| Original 26.1.1-3 | 2026.2.25 | 2026.2.25 | 26.0.1 | 8 of 16 |
| Replacement 26.9.4-1 | 2026.10.23 | 2026.10.23 | 26.2.2 | 0 of 16 |

The checked bundles were the CA package's `ssl/cacert.pem`, certifi's
`site-packages/certifi/cacert.pem`, and pip's
`site-packages/pip/_vendor/certifi/cacert.pem`. Each replacement bundle rejected
every supplied chain with an issuer-trust error; there were no unrelated
verification failures. The original bundles accepted eight chains each.

The [evidence record](evidence/miniforge-26.9.4-1-payload.json) retains installer,
bundle and chain checksums, package versions/builds and per-chain results. The
downloaded archive contained 16 PEM files at this check. The verification
commands used local files only.

The Linux aarch64 installer checksum is also pinned from the official release;
its payload was not inspected in this run. These four CSE trials use x86_64.

## Check each live installation

The original installer's result shows why a replacement is needed. It does not
prove that an existing prefix still has those bytes: an administrator or user
may have changed its packages or trust configuration in place. Read its
`conda-meta` records and CA files with the maintenance interpreter before and
after the Spack update. Do not activate or run the trial's installed programs
for this inspection.

Check both Core environment references and any other workspace sharing the
store. Record CA-path overrides such as `SSL_CERT_FILE`, `SSL_CERT_DIR`,
`REQUESTS_CA_BUNDLE`, `CURL_CA_BUNDLE` and Conda's `ssl_verify`; those may select
another trust source. Separate environments and independent pip/certifi copies
are outside the replacement base's coverage.

Only mark a system's Miniforge update complete after its reviewed overlay,
explicit roots, locks, installation and static payload checks all agree. This
assessment does not establish exploitation, network exposure, application
qualification or remediation of unrelated Python installations.
