# Is this copy the real one?

CouchPilot comes from two places only: <https://couchpilot.smartfront.ai> and <https://github.com/SmartStoreAI/couchpilot>.

**In the app:** open **Settings** and look at the bottom. It says whether every file is as its maker signed it.

**The download, before you open it:** with `CouchPilot.zip` and `CouchPilot.zip.sig` from our page in one folder, run

```
echo 'maker ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIOEZyVlplPEn09MDAkPSy9Vf/JtC4B7xJCBn6YfOGeox' > maker
ssh-keygen -Y verify -f maker -I maker -n couchpilot -s CouchPilot.zip.sig < CouchPilot.zip
```

`Good "couchpilot" signature` means that it is ours, unchanged. The installer checks the download's checksum by itself.

The same key signs our commits. Each version's fingerprint is also written into the Bitcoin blockchain through OpenTimestamps, so its date can be proved without trusting us.

# Found a hole?

Please do not open an issue for it. Use **Report a vulnerability** under **Security** on our GitHub page; only we can read it.
