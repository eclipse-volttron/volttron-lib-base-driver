"""Interfaces installed while the driver runs are found (volttron-lib-base-driver #39)."""
import importlib
import pkgutil
import sys
import uuid

import pytest

from volttron.driver import interfaces
from volttron.driver.base import interface_discovery
from volttron.driver.base.interfaces import BaseInterface

INTERFACE_MODULE = '''
from volttron.driver.base.interfaces import BaseInterface


class Probe(BaseInterface):
    pass
'''


@pytest.fixture
def site_dir(tmp_path, monkeypatch):
    """An empty site directory standing in for site-packages, with sys.path and sys.modules restored afterwards."""
    site = tmp_path / "site-packages"
    site.mkdir()
    monkeypatch.setattr(interface_discovery, "_site_dirs", lambda: [site])
    monkeypatch.setattr(interface_discovery, "_seen", set())
    monkeypatch.setattr(sys, "path", list(sys.path))
    before = set(sys.modules)
    yield site
    for name in set(sys.modules) - before:
        if name.startswith("volttron.driver.interfaces."):
            del sys.modules[name]
    importlib.invalidate_caches()


def make_interface(root, name=None):
    """A checkout-style tree ``root/src/volttron/driver/interfaces/<name>/<name>.py``; returns (name, src)."""
    name = name or f"probe{uuid.uuid4().hex[:8]}"
    package = root / "src" / "volttron" / "driver" / "interfaces" / name
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("")
    (package / f"{name}.py").write_text(INTERFACE_MODULE)
    return name, root / "src"


def listed():
    return {m.name for m in pkgutil.iter_modules(interfaces.__path__)}


def test_an_editable_install_after_start_up_is_found(site_dir, tmp_path):
    name, src = make_interface(tmp_path / "checkout")
    (site_dir / f"volttron_lib_{name}_driver.pth").write_text(f"{src}\n")
    assert name not in listed()
    assert interface_discovery.refresh_interfaces() == [str(src)]
    assert name in listed()
    importlib.import_module(f"volttron.driver.interfaces.{name}.{name}")


def test_a_relative_path_is_relative_to_the_site_directory(site_dir):
    name, src = make_interface(site_dir / "nested")
    (site_dir / "relative.pth").write_text("nested/src\n")
    assert interface_discovery.refresh_interfaces() == [str(site_dir / "nested" / "src")]
    assert name in listed()


def test_import_lines_never_run_and_other_paths_are_ignored(site_dir, tmp_path):
    other = tmp_path / "not-an-interface"
    other.mkdir()
    (site_dir / "other.pth").write_text(
        "# a comment\n"
        "import sys; sys._interface_discovery_ran = True\n"
        f"{other}\n"
        f"{tmp_path / 'missing'}\n")
    assert interface_discovery.refresh_interfaces() == []
    assert not hasattr(sys, "_interface_discovery_ran")
    assert str(other) not in sys.path


def test_files_present_at_start_up_are_not_read_again(site_dir, tmp_path, monkeypatch):
    name, src = make_interface(tmp_path / "checkout")
    pth = site_dir / "old.pth"
    pth.write_text(f"{src}\n")
    monkeypatch.setattr(interface_discovery, "_seen", {pth})     # Python read it when the process started
    assert interface_discovery.refresh_interfaces() == []
    assert str(src) not in sys.path


def test_each_new_file_is_read_once(site_dir, tmp_path):
    name, src = make_interface(tmp_path / "checkout")
    (site_dir / "once.pth").write_text(f"{src}\n")
    assert interface_discovery.refresh_interfaces() == [str(src)]
    assert interface_discovery.refresh_interfaces() == []
    assert sys.path.count(str(src)) == 1


def test_get_interface_subclass_finds_an_editable_install_made_after_start_up(site_dir, tmp_path):
    name, src = make_interface(tmp_path / "checkout")
    (site_dir / f"{name}.pth").write_text(f"{src}\n")
    cls = BaseInterface.get_interface_subclass(name)
    assert cls.__name__ == "Probe" and cls.__module__ == f"volttron.driver.interfaces.{name}.{name}"


def test_get_interface_subclass_finds_a_wheel_install_into_a_new_directory(site_dir, tmp_path):
    """A wheel unpacks into a site directory already on sys.path that had no volttron/driver/interfaces yet."""
    sys.path.append(str(tmp_path / "wheel-site"))
    listed()                                                     # the namespace path is computed without it
    name, src = make_interface(tmp_path / "unpacked")
    (tmp_path / "wheel-site").mkdir()
    (src / "volttron").rename(tmp_path / "wheel-site" / "volttron")
    assert name not in listed()
    assert BaseInterface.get_interface_subclass(name).__name__ == "Probe"


def test_a_real_miss_still_raises(site_dir):
    with pytest.raises(ModuleNotFoundError):
        BaseInterface.get_interface_subclass("no_such_interface_here")
