# CSE build workspace

Before continuing a build, correcting a package, or reconciling overlays, read
`BUILD-AGENT.md` and `BUILD-CONTEXT.yaml` in this directory. Follow the operator's
selected environment, compiler surface, and node context. Preserve the shared
root specs in `environments/*/*/spack.yaml`; machine configuration belongs to
the recorded includes. Use `permissions` with writers stopped before a builder
handoff, and `verify` for the release gate.
