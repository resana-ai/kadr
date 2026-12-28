# SSH access to the preview guest

`vagrant-qemu` 0.8.0 uses `ssh_host` for the client connection. That option leaves the host side of the QEMU port forward unspecified. The wrapper in `qemu.sh` binds the sole SSH forward to `127.0.0.1` and stops if it does not recognize the expected rule. Run Vagrant on the same host as the guest.

See the [deployment guide](../../../docs/guide/en/deployment.md) for the preview steps.
