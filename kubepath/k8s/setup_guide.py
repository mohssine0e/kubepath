"""OS-specific Kubernetes setup instructions."""

from kubepath.console import get_console
from kubepath.k8s.detector import OSInfo


# Setup instructions organized by OS and provider
SETUP_INSTRUCTIONS = {
    "macos": {
        "docker-desktop": {
            "name": "Docker Desktop (Recommended)",
            "description": "Easy to use, includes Kubernetes with one click",
            "install": [
                "brew install --cask docker",
                "# Or download from: https://www.docker.com/products/docker-desktop",
                "# Then enable Kubernetes in Docker Desktop Settings > Kubernetes",
            ],
            "docs": "https://docs.docker.com/desktop/install/mac-install/",
        },
        "minikube": {
            "name": "Minikube",
            "description": "Lightweight, good for learning",
            "install": [
                "brew install minikube",
                "minikube start",
            ],
            "docs": "https://minikube.sigs.k8s.io/docs/start/",
        },
        "kind": {
            "name": "KinD (Kubernetes in Docker)",
            "description": "Fast, runs K8s inside Docker containers",
            "install": [
                "brew install kind",
                "kind create cluster",
            ],
            "docs": "https://kind.sigs.k8s.io/docs/user/quick-start/",
        },
        "rancher-desktop": {
            "name": "Rancher Desktop",
            "description": "Alternative to Docker Desktop with K8s included",
            "install": [
                "brew install --cask rancher",
            ],
            "docs": "https://rancherdesktop.io/",
        },
    },
    "linux": {
        "minikube": {
            "name": "Minikube (Recommended)",
            "description": "Works well on Linux with various drivers",
            "install": [
                "curl -LO https://storage.googleapis.com/minikube/releases/latest/minikube-linux-amd64",
                "sudo install minikube-linux-amd64 /usr/local/bin/minikube",
                "minikube start",
            ],
            "docs": "https://minikube.sigs.k8s.io/docs/start/",
        },
        "k3s": {
            "name": "K3s (Lightweight)",
            "description": "Minimal K8s, great for low-resource systems",
            "install": [
                "curl -sfL https://get.k3s.io | sh -",
                "# kubectl is included as k3s kubectl",
                "sudo ln -s /usr/local/bin/k3s /usr/local/bin/kubectl",
            ],
            "docs": "https://k3s.io/",
        },
        "microk8s": {
            "name": "MicroK8s (Ubuntu/Snap)",
            "description": "Easy installation via snap, good for Ubuntu",
            "install": [
                "sudo snap install microk8s --classic",
                "sudo usermod -a -G microk8s $USER",
                "sudo chown -f -R $USER ~/.kube",
                "microk8s enable dns storage",
                "alias kubectl='microk8s kubectl'",
            ],
            "docs": "https://microk8s.io/docs/getting-started",
        },
        "kind": {
            "name": "KinD (Kubernetes in Docker)",
            "description": "Requires Docker, fast cluster creation",
            "install": [
                "# Install Docker first if not installed",
                "curl -Lo ./kind https://kind.sigs.k8s.io/dl/latest/kind-linux-amd64",
                "chmod +x ./kind",
                "sudo mv ./kind /usr/local/bin/kind",
                "kind create cluster",
            ],
            "docs": "https://kind.sigs.k8s.io/docs/user/quick-start/",
        },
    },
    "windows": {
        "docker-desktop": {
            "name": "Docker Desktop with WSL2 (Recommended)",
            "description": "Best option for Windows, requires WSL2",
            "install": [
                "# 1. Enable WSL2: wsl --install",
                "# 2. Download Docker Desktop from docker.com",
                "# 3. Enable Kubernetes in Settings > Kubernetes",
            ],
            "docs": "https://docs.docker.com/desktop/install/windows-install/",
        },
        "minikube": {
            "name": "Minikube",
            "description": "Works with Hyper-V or WSL2",
            "install": [
                "# Using winget:",
                "winget install minikube",
                "minikube start",
            ],
            "docs": "https://minikube.sigs.k8s.io/docs/start/",
        },
    },
    "wsl": {
        "docker-desktop": {
            "name": "Docker Desktop (Recommended for WSL)",
            "description": "Install on Windows, integrates with WSL",
            "install": [
                "# Install Docker Desktop on Windows",
                "# Enable WSL integration in Docker Desktop Settings",
            ],
            "docs": "https://docs.docker.com/desktop/wsl/",
        },
        "minikube": {
            "name": "Minikube in WSL",
            "description": "Native Linux minikube inside WSL",
            "install": [
                "curl -LO https://storage.googleapis.com/minikube/releases/latest/minikube-linux-amd64",
                "sudo install minikube-linux-amd64 /usr/local/bin/minikube",
                "minikube start --driver=docker",
            ],
            "docs": "https://minikube.sigs.k8s.io/docs/start/",
        },
    },
}

KUBECTL_INSTALL = {
    "macos": {
        "install": [
            "brew install kubectl",
            "# Or download directly:",
            "curl -LO 'https://dl.k8s.io/release/$(curl -L -s https://dl.k8s.io/release/stable.txt)/bin/darwin/arm64/kubectl'",
            "chmod +x kubectl && sudo mv kubectl /usr/local/bin/",
        ],
        "docs": "https://kubernetes.io/docs/tasks/tools/install-kubectl-macos/",
    },
    "linux": {
        "install": [
            "curl -LO 'https://dl.k8s.io/release/$(curl -L -s https://dl.k8s.io/release/stable.txt)/bin/linux/amd64/kubectl'",
            "chmod +x kubectl",
            "sudo mv kubectl /usr/local/bin/",
        ],
        "docs": "https://kubernetes.io/docs/tasks/tools/install-kubectl-linux/",
    },
    "windows": {
        "install": [
            "# Using winget:",
            "winget install -e --id Kubernetes.kubectl",
            "# Or download from:",
            "# https://dl.k8s.io/release/v1.28.0/bin/windows/amd64/kubectl.exe",
        ],
        "docs": "https://kubernetes.io/docs/tasks/tools/install-kubectl-windows/",
    },
}


def show_setup_guide(os_info: OSInfo) -> None:
    """Display K8s setup instructions for the detected OS.

    Args:
        os_info: The detected operating system information.
    """
    console = get_console()

    console.print("\n[warning]Kubernetes cluster not detected[/warning]\n")

    # Determine which instructions to show
    if os_info.is_wsl:
        os_key = "wsl"
        os_display = "WSL (Windows Subsystem for Linux)"
    else:
        os_key = os_info.name
        os_display = os_info.name.capitalize()

    instructions = SETUP_INSTRUCTIONS.get(os_key, {})

    if not instructions:
        console.print(f"[hint]No specific instructions for {os_display}.[/hint]")
        console.print("[hint]Visit https://kubernetes.io/docs/setup/ for general setup guidance.[/hint]")
        return

    console.print(f"[info]Setup options for {os_display}:[/info]\n")

    for provider_key, info in instructions.items():
        console.print(f"[chapter]{info['name']}[/chapter]")
        if "description" in info:
            console.print(f"  [hint]{info['description']}[/hint]")

        console.print()
        for cmd in info.get("install", []):
            if cmd.startswith("#"):
                console.print(f"  [hint]{cmd}[/hint]")
            else:
                console.print(f"  [info]$ {cmd}[/info]")

        if "docs" in info:
            console.print(f"  [hint]Docs: {info['docs']}[/hint]")
        console.print()


def show_kubectl_install(os_info: OSInfo) -> None:
    """Display kubectl installation instructions for the detected OS.

    Args:
        os_info: The detected operating system information.
    """
    console = get_console()

    console.print("\n[warning]kubectl not found[/warning]\n")

    # WSL can use Linux instructions
    os_key = "linux" if os_info.is_wsl else os_info.name

    info = KUBECTL_INSTALL.get(os_key, {})

    if not info:
        console.print("[hint]Visit https://kubernetes.io/docs/tasks/tools/ to install kubectl.[/hint]")
        return

    console.print("[info]Install kubectl:[/info]\n")

    for cmd in info.get("install", []):
        if cmd.startswith("#"):
            console.print(f"  [hint]{cmd}[/hint]")
        else:
            console.print(f"  [info]$ {cmd}[/info]")

    if "docs" in info:
        console.print(f"\n  [hint]Docs: {info['docs']}[/hint]")
