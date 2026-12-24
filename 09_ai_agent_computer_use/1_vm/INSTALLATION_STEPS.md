# Install VMWare

https://www.vmware.com/products/desktop-hypervisor/workstation-and-fusion

- Windows / Linux host: **VMware Workstation Pro**
- macOS host: **VMware Fusion** (on Apple Silicon the guest must be the **ARM64** Windows 11 — see 1c)

Sections below that differ between the two are split into
_VMware Workstation (Windows host)_ and _VMware Fusion (macOS host)_ variants.

# Install Windows 11

1a. Visit [Microsoft Evaluation Center](https://info.microsoft.com/ww-landing-windows-11-enterprise.html), accept the Terms of Service, and download a **Windows 11 Enterprise Evaluation (90-day trial, English, United States)** ISO file [~6GB] 64-bit edition !!

1b. Visit [Windows Software Download center](https://www.microsoft.com/en-us/software-download/windows11), download **Windows 11 (multi-edition ISO for x64 devices)** - Win11_24H2_English_x64.iso [~6GB]

1c. For ARM64 (MacOS), [Windows Software Download center](https://www.microsoft.com/en-us/software-download/windows11arm64), download **Windows 11 (multi-edition ISO for Arm64 devices)** - Win11_25H2_EnglishInternational_Arm64_v2.iso

## Windows Installation steps:

Encryption password: 12345678

Set Memory (RAM) to 8GB or 16GB

Computer name: CUVM

When reaching the "Sign in" screen with Microsoft account
Shift + F10 => opens command prompt
Write `start ms-cxh:localonly` and hit Enter

Create a local user:
Lukas
1234

## Windows After-Installation steps:

Edit a Power plan.

- Turn off display - never
- Put the computer to sleep - never

Install VMWare Tools = Enable copy-paste from host machine

Install NodeJS
Install Python
Install uv
Install VSCode

## Share a MCP server project

Only `../2_mcp_cu_server` has to end up inside the VM — the agents and
OmniParser run on the host. Whatever method you use, **never copy `.venv/` or
`__pycache__/` into the VM**: the host venv is unusable there (host-OS
binaries) and its paths are too long for Windows. `uv sync` inside the VM
rebuilds it.

### VMware Workstation (Windows host)

1. Right click on Computer in "My Computer" sidebar in WMware
2. Choose settings
3. Select Options tab
4. Select Shared Folders
5. Add new with path to the project

6. In the Virtual PC choose Network
7. Choose vmware-host computer
8. Choose Shared Folders
9. Choose the Folder where is share the whole project
10. Copy it into a C:/Projects

11. Open it in VSCode

### VMware Fusion (macOS host)

Fusion Shared Folders **do not exist for a Windows 11 ARM guest on Apple
Silicon** — VM Settings has no _Sharing_ pane and `\\vmware-host` never appears
in the guest
([Broadcom docs](https://techdocs.broadcom.com/us/en/vmware-cis/desktop-hypervisors/fusion-pro/26H1/using-vmware-fusion/sharing-files-between-windows-and-your-mac/guest-operating-systems-that-support-shared-folders.html):
"Shared Folder is not supported for Windows 11 ARM GOS on Apple Silicon
hosts"). Use one of these instead.

**A. Drag & drop a zip (simplest)**

1. On the Mac, zip the server folder _without_ the venv:

   ```bash
   cd Version_3/9_ai_agent_computer_use
   zip -r ~/Desktop/2_mcp_cu_server.zip 2_mcp_cu_server \
       -x '2_mcp_cu_server/.venv/*' '*/__pycache__/*' '*/.DS_Store'
   ```

2. Drag `2_mcp_cu_server.zip` from Finder onto the VM desktop or an Explorer
   window (needs VMware Tools; drag & drop is on by default under
   VM Settings > Isolation). Dragging the folder itself fails with
   _"The name of the file in the virtual machine is too long"_ — that is the
   `.venv` again.

3. In the VM: right click the zip > **Extract All...** into
   `C:\Projects\ai-agents-course\Version_3\9_ai_agent_computer_use\`
   (or PowerShell: `Expand-Archive .\2_mcp_cu_server.zip <target> -Force`).

**B. SMB share from the Mac (a live share, like Workstation's Shared Folders)**

1. Mac: System Settings > General > Sharing > **File Sharing** on > ⓘ >
   add the project folder under _Shared Folders_.
2. **Options...** > tick _Share files and folders using SMB_ **and tick your
   account under _Windows File Sharing_** (enter your Mac password). Without
   this tick macOS has no SMB hash for the account and every login from
   Windows fails with "The specified network password is not correct".
3. In the VM the Mac is the `.1` address of the VM's NAT subnet
   (`ipconfig` > Default Gateway is `x.x.x.2` > the Mac is `x.x.x.1`;
   `\\<MacName>.local` usually works too). Sign in with the **Mac** account,
   not the Windows one:

   ```powershell
   net use Z: \\192.168.253.1\ai-agents-course /user:<mac-short-username> /persistent:yes
   robocopy Z:\Version_3\9_ai_agent_computer_use\2_mcp_cu_server `
       C:\Projects\ai-agents-course\Version_3\9_ai_agent_computer_use\2_mcp_cu_server `
       /E /XD .venv __pycache__
   ```

4. Open it in VSCode

## Run the MCP server inside the VM

The server to run is `../2_mcp_cu_server` (MCP 2026-07-28, `mcp==2.0.0`):

```powershell
cd C:\Projects\ai-agents-course\Version_3\9_ai_agent_computer_use\2_mcp_cu_server
uv sync
uv run python server.py --dry-run     # first: watch what an agent would do
uv run python server.py               # then for real: http://0.0.0.0:8000/mcp
```

Check it from the host once it is reachable (port forwarding on Workstation,
the VM's IP on Fusion — see below):

```bash
cd Version_3/9_ai_agent_computer_use/2_mcp_cu_server
uv run python client.py --url http://localhost:8000/mcp     # Workstation
uv run python client.py --url http://<vm-ip>:8000/mcp       # Fusion
```

The `instructions` line it prints should say "This is a Windows desktop" — the
server tells the agents which keyboard shortcuts apply, so nothing in the
agents needs to know it is driving Windows.

## Windows Firewall (both hypervisors)

Traffic from the host — port-forwarded or direct — still passes the guest
firewall. On the first `uv run python server.py` Windows pops up a firewall
dialog: allow Python on **Private and Public** networks (the VMware NAT
network is usually classified as _Public_). Or, in an Administrator
PowerShell:

```powershell
New-NetFirewallRule -DisplayName "MCP Computer Control 8000" -Direction Inbound `
    -Protocol TCP -LocalPort 8000 -Action Allow -Profile Any
```

## Port forwarding

### VMware Workstation (Windows host)

1. In the top menu bar in VMWare select Edit > Virtual Network Editor
2. Click on VMnet 8 - NAT
3. Click on "Change Settings" > Select Yes
4. Click on VMnet 8 - NAT
5. Click on NAT Settings...
6. Click on Add...
7. Set:
   Host Port: 8000
   Virtual machine IP address: <Virtual machine IP adress>
   Virtual machine port: 8000
   Description: MCP Computer Control

The agents' default `MCP_SERVER_URL=http://127.0.0.1:8000/mcp` then works
unchanged.

### VMware Fusion (macOS host)

Fusion has no Virtual Network Editor — and you do not need port forwarding:
the Mac has its own interface on the VM's NAT subnet, so it reaches the VM
directly.

1. Find the VM's IP: `ipconfig` in the VM (IPv4 Address, e.g.
   `192.168.253.128`), or on the Mac
   `grep -E "lease|hostname" /var/db/vmware/vmnet-dhcpd-vmnet8.leases`.
   Fusion's DHCP hands the same address to the same VM every time.
2. Point the host side at it — `client.py --url http://<vm-ip>:8000/mcp` (above)
   and, for the agents, copy `.env.example` to `.env` in
   `4_langgraph_agent_react/` and `5_langgraph_agent_planexecute/` and set:

   ```
   MCP_SERVER_URL=http://<vm-ip>:8000/mcp
   ```

Optional — only if you insist on `localhost:8000` on the Mac: add
`8000 = <vm-ip>:8000` under `[incomingtcp]` in
`/Library/Preferences/VMware Fusion/vmnet8/nat.conf` (sudo), then restart
Fusion's virtual networking (the VM keeps running, its network blips):

```bash
sudo "/Applications/VMware Fusion.app/Contents/Library/vmnet-cli" --stop
sudo "/Applications/VMware Fusion.app/Contents/Library/vmnet-cli" --start
```

Do not run `--configure` (it regenerates the file). The host port is then
open on every Mac interface, i.e. also towards your LAN.
