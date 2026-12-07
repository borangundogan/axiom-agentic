# Future deployment for a private AXIOM service

Start with a trusted host and a local-only deployment. Install the tagged source or built package independently of the knowledge volume. Supply vault and state locations through a per-host config, and preserve the vault identity and relative note paths when migrating. Store manifests, glossary data, and secrets in separately protected local configuration. The public source repository contains synthetic fixtures and implementation.

- Run as a dedicated least-privilege account. Mount the approved legacy vault read-only. Place managed memory, the review inbox, revisions, and derived state on distinct paths with only the required write access.
- Bind any future service to loopback first. For remote access, use an authenticated private connection with scoped identities, TLS as appropriate, revocable credentials, and separate read, draft, and review permissions. Review the hosted-context boundary separately from access to the private service.
- Back up canonical Markdown, revision snapshots, and recovery-critical configuration to encrypted storage. Test restoration, vault identity validation, and rebuilding the derived index. Back up content and secrets under separate access controls.
- Keep logs to timings, error categories, and opaque request identifiers. Establish health checks, bounded request sizes, and rotation and revocation procedures. Test concurrent writers and recovery before introducing multi-user writes or a synchronization client.
- Validate a local read-only release with approved fixtures, then pilot on a private host only after approval. Keep the public Git repository and private knowledge volume separate throughout.

This document is deployment preparation. The v0.2.0 CLI remains local and the release provisioned no service or infrastructure.
