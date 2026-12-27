# Security

## Verify your copy

Official sources:

- <https://couchpilot.smartfront.ai>
- <https://github.com/SmartStoreAI/couchpilot>

**In the app:** the bottom of **Settings** shows whether your copy is original.

**Before installing:** put `CouchPilot.zip` and [CouchPilot.zip.sig](https://couchpilot.smartfront.ai/CouchPilot.zip.sig) in one folder, then run:

```
echo 'maker ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIOEZyVlplPEn09MDAkPSy9Vf/JtC4B7xJCBn6YfOGeox' > maker
ssh-keygen -Y verify -f maker -I maker -n couchpilot -s CouchPilot.zip.sig < CouchPilot.zip
```

An original copy prints `Good "couchpilot" signature`.

- The install command verifies the download's checksum.
- Commits are signed with the same key.
- Releases are timestamped with OpenTimestamps.

## Protected

- **Pairing:** each code works once, for one device, for 10 minutes. 10 wrong codes block pairing for 5 minutes.
- **Paired devices:** you are notified of new ones. Remove one, or use **Sign Out All Others**. Unused devices expire after 90 days.
- **Movie Night guests:** can only vote and enter a name and a mood.
- **External agents:** can only play, pause and search. Screen access is off by default. Volume limit: 40. No access to Chrome or your chats. They must ask before replacing what you are watching.
- **Spudnik:** no access to your files, Terminal or passwords. Opens only websites you added. Never passes a site's human check for you: you tap it yourself. Codex and Antigravity also run in a macOS sandbox.
- **TV:** commands go only to your paired TV.
- **Away From Home:** encrypted, and limited to your Tailscale devices.

## Not protected

- **Local traffic is not encrypted.** Do not use CouchPilot on public Wi-Fi without Tailscale.
- **Paired devices have full control** of the TV and can use your AI plan.
- **Spudnik uses your account on websites you add.** Do not add your bank or email.
- **Debugging gives full control of the TV** to every computer you approve on it. USB debugging is not encrypted. Turn it on only on a network you trust. It is optional.
- **Prompt injection is possible.** A malicious web page could mislead Spudnik. He asks before confirming anything in shops and settings.

## Report a security issue

Do not open a public issue. On GitHub, go to **Security > Report a vulnerability**. Reports are private.
