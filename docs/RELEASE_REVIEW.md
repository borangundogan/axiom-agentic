# v0.2.1 release review

## Publication and licensing

The public release repository is `borangundogan/axiom-agentic`. The branch starts from annotated `v0.2.0` at `37c4461`. Review the staged diff and Git history before publishing: credentials, raw private notes, live vault paths, approval manifests, evaluation inputs and results, and environment-specific configuration stay outside the release. Git ignore covers the local workspace, databases, vault metadata, and managed notes at the checkout root. The private pilot takes place outside the checkout for an additional boundary. Ignore rules cannot protect files already tracked or force-added.

The repository has no detected license on GitHub, no license file, and no package license declaration. Public visibility permits normal GitHub browsing and forking under GitHub's terms; it does not supply a general open-source license. The owner should select a license explicitly before granting redistribution or modification rights. This candidate leaves licensing unchanged. [GitHub licensing guidance](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/licensing-a-repository)

## CI

Regression CI runs from pushes and pull requests on a GitHub-hosted Linux runner. It uses Python 3.12, the checked-in dependency lock, full-commit pins for GitHub's checkout and setup actions, and a read-only token. Checkout does not persist Git credentials. It neither consumes project secrets nor uploads logs or pilot artifacts. [GitHub workflow permissions](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#permissions)

The candidate is ready for human review after CI and the staged-diff check. Keep stable tags and the default branch at their current release until publication of the candidate has been reviewed.
