"""Unit tests for k8s setup_guide module."""

import pytest
from io import StringIO
from unittest.mock import patch

from rich.console import Console

from kubepath.k8s.detector import OSInfo
from kubepath.k8s.setup_guide import (
    SETUP_INSTRUCTIONS,
    KUBECTL_INSTALL,
    show_setup_guide,
    show_kubectl_install,
)


def make_test_console() -> tuple[Console, StringIO]:
    """Create a test console that captures output."""
    output = StringIO()
    console = Console(file=output, force_terminal=True, width=100)
    return console, output


class TestSetupInstructions:
    """Tests for SETUP_INSTRUCTIONS constant."""

    def test_has_macos_instructions(self):
        """Test macOS instructions are defined."""
        assert "macos" in SETUP_INSTRUCTIONS
        assert len(SETUP_INSTRUCTIONS["macos"]) > 0

    def test_has_linux_instructions(self):
        """Test Linux instructions are defined."""
        assert "linux" in SETUP_INSTRUCTIONS
        assert len(SETUP_INSTRUCTIONS["linux"]) > 0

    def test_has_windows_instructions(self):
        """Test Windows instructions are defined."""
        assert "windows" in SETUP_INSTRUCTIONS
        assert len(SETUP_INSTRUCTIONS["windows"]) > 0

    def test_has_wsl_instructions(self):
        """Test WSL-specific instructions are defined."""
        assert "wsl" in SETUP_INSTRUCTIONS
        assert len(SETUP_INSTRUCTIONS["wsl"]) > 0

    def test_macos_has_docker_desktop(self):
        """Test macOS has Docker Desktop option."""
        assert "docker-desktop" in SETUP_INSTRUCTIONS["macos"]
        info = SETUP_INSTRUCTIONS["macos"]["docker-desktop"]
        assert "name" in info
        assert "install" in info

    def test_linux_has_minikube(self):
        """Test Linux has minikube option."""
        assert "minikube" in SETUP_INSTRUCTIONS["linux"]

    def test_linux_has_k3s(self):
        """Test Linux has k3s option."""
        assert "k3s" in SETUP_INSTRUCTIONS["linux"]


class TestKubectlInstall:
    """Tests for KUBECTL_INSTALL constant."""

    def test_has_macos_instructions(self):
        """Test macOS kubectl install instructions."""
        assert "macos" in KUBECTL_INSTALL
        assert "install" in KUBECTL_INSTALL["macos"]

    def test_has_linux_instructions(self):
        """Test Linux kubectl install instructions."""
        assert "linux" in KUBECTL_INSTALL
        assert "install" in KUBECTL_INSTALL["linux"]

    def test_has_windows_instructions(self):
        """Test Windows kubectl install instructions."""
        assert "windows" in KUBECTL_INSTALL
        assert "install" in KUBECTL_INSTALL["windows"]


class TestShowSetupGuide:
    """Tests for show_setup_guide function."""

    def test_shows_macos_guide(self):
        """Test shows macOS setup guide."""
        console, output = make_test_console()
        os_info = OSInfo(system="Darwin", name="macos")

        with patch("kubepath.k8s.setup_guide.get_console", return_value=console):
            show_setup_guide(os_info)

        result = output.getvalue()
        assert "Setup options" in result
        assert "Macos" in result or "macos" in result.lower()
        assert "Docker Desktop" in result

    def test_shows_linux_guide(self):
        """Test shows Linux setup guide."""
        console, output = make_test_console()
        os_info = OSInfo(system="Linux", name="linux")

        with patch("kubepath.k8s.setup_guide.get_console", return_value=console):
            show_setup_guide(os_info)

        result = output.getvalue()
        assert "Setup options" in result
        assert "Minikube" in result

    def test_shows_windows_guide(self):
        """Test shows Windows setup guide."""
        console, output = make_test_console()
        os_info = OSInfo(system="Windows", name="windows")

        with patch("kubepath.k8s.setup_guide.get_console", return_value=console):
            show_setup_guide(os_info)

        result = output.getvalue()
        assert "Setup options" in result
        assert "Windows" in result

    def test_shows_wsl_guide(self):
        """Test shows WSL-specific guide."""
        console, output = make_test_console()
        os_info = OSInfo(system="Linux", name="linux", is_wsl=True)

        with patch("kubepath.k8s.setup_guide.get_console", return_value=console):
            show_setup_guide(os_info)

        result = output.getvalue()
        assert "WSL" in result

    def test_handles_unknown_os(self):
        """Test handles unknown OS gracefully."""
        console, output = make_test_console()
        os_info = OSInfo(system="FreeBSD", name="unknown")

        with patch("kubepath.k8s.setup_guide.get_console", return_value=console):
            show_setup_guide(os_info)

        result = output.getvalue()
        # Should show some message, not crash
        assert "kubernetes.io" in result.lower() or "unknown" in result.lower()

    def test_shows_not_detected_message(self):
        """Test shows cluster not detected message."""
        console, output = make_test_console()
        os_info = OSInfo(system="Darwin", name="macos")

        with patch("kubepath.k8s.setup_guide.get_console", return_value=console):
            show_setup_guide(os_info)

        result = output.getvalue()
        assert "not detected" in result.lower()


class TestShowKubectlInstall:
    """Tests for show_kubectl_install function."""

    def test_shows_macos_instructions(self):
        """Test shows macOS kubectl install instructions."""
        console, output = make_test_console()
        os_info = OSInfo(system="Darwin", name="macos")

        with patch("kubepath.k8s.setup_guide.get_console", return_value=console):
            show_kubectl_install(os_info)

        result = output.getvalue()
        assert "kubectl" in result.lower()
        assert "brew" in result.lower() or "curl" in result.lower()

    def test_shows_linux_instructions(self):
        """Test shows Linux kubectl install instructions."""
        console, output = make_test_console()
        os_info = OSInfo(system="Linux", name="linux")

        with patch("kubepath.k8s.setup_guide.get_console", return_value=console):
            show_kubectl_install(os_info)

        result = output.getvalue()
        assert "kubectl" in result.lower()
        assert "curl" in result.lower()

    def test_shows_linux_instructions_for_wsl(self):
        """Test shows Linux instructions for WSL."""
        console, output = make_test_console()
        os_info = OSInfo(system="Linux", name="linux", is_wsl=True)

        with patch("kubepath.k8s.setup_guide.get_console", return_value=console):
            show_kubectl_install(os_info)

        result = output.getvalue()
        # WSL should use Linux instructions
        assert "curl" in result.lower()

    def test_shows_not_found_message(self):
        """Test shows kubectl not found message."""
        console, output = make_test_console()
        os_info = OSInfo(system="Darwin", name="macos")

        with patch("kubepath.k8s.setup_guide.get_console", return_value=console):
            show_kubectl_install(os_info)

        result = output.getvalue()
        assert "not found" in result.lower()

    def test_handles_unknown_os(self):
        """Test handles unknown OS gracefully."""
        console, output = make_test_console()
        os_info = OSInfo(system="FreeBSD", name="unknown")

        with patch("kubepath.k8s.setup_guide.get_console", return_value=console):
            show_kubectl_install(os_info)

        result = output.getvalue()
        # Should show generic message
        assert "kubernetes.io" in result.lower()
