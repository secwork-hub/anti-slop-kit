# Security Policy

## Supported Versions

We release patches for security vulnerabilities for the following versions:

| Version | Supported          |
| ------- | ------------------ |
| latest  | :white_check_mark: |
| < latest | :x:                |

## Reporting a Vulnerability

We take security vulnerabilities seriously. If you discover a security issue,
please report it responsibly.

### How to Report

**Please do NOT report security vulnerabilities through public issues.**

Instead, please report them via a **confidential issue**: open a new issue in the
[issue tracker](https://gitlab.com/ameobius-ai/anti-slop-kit/-/issues/new?issue[confidential]=true)
and tick the Confidential checkbox, so the report stays private.

### What to Include

Please include:

- Type of issue (e.g., buffer overflow, SQL injection, cross-site scripting)
- Full paths of source file(s) related to the manifestation of the issue
- Location of the affected source code (tag/branch/commit or direct URL)
- Any special configuration required to reproduce the issue
- Step-by-step instructions to reproduce the issue
- Proof-of-concept or exploit code (if possible)
- Impact of the issue, including how an attacker might exploit it

### What to Expect

- **Acknowledgment**: We will acknowledge receipt of your report within 48 hours
- **Initial Response**: We will provide an initial response within 7 days
- **Updates**: We will keep you informed of our progress
- **Resolution**: We will work to fix the issue and release a patch

### Disclosure Policy

When we receive a security bug report, we will:

1. Confirm the problem and determine affected versions
2. Audit code to find any similar problems
3. Prepare fixes for all supported versions
4. Release patches as soon as possible

We kindly ask that you:

- Give us reasonable time to fix the issue before disclosure
- Do not exploit the vulnerability
- Make a good faith effort to avoid privacy violations

## Security Best Practices

When using this project:

- Keep dependencies up to date
- Use the latest stable version
- Follow security best practices in your own code
- Review code changes before merging

## Contact

For security-related inquiries, please use the reporting method above.

For general questions, please use the [issue tracker](https://gitlab.com/ameobius-ai/anti-slop-kit/-/issues).
