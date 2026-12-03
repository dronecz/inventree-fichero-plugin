import sys
import types

import pytest


def pytest_addoption(parser):
    parser.addoption("--integration", action="store_true", default=False)


@pytest.fixture
def inventree_api_stubs(monkeypatch):
    """Provide the host API for isolated driver unit tests, not integration tests."""
    from django.conf import settings
    from rest_framework import serializers

    if not settings.configured:
        settings.configure(USE_I18N=False, SECRET_KEY="unit-test")

    class LabelPrinterBaseDriver:
        class PrintingOptionsSerializer(serializers.Serializer):
            copies = serializers.IntegerField(default=1)

    class InvenTreePlugin:
        pass

    class MachineDriverMixin:
        pass

    class UserInterfaceMixin:
        pass

    machine = types.ModuleType("machine")
    machine.__path__ = []
    machine_types = types.ModuleType("machine.machine_types")
    machine_types.__path__ = []
    label_printer = types.ModuleType("machine.machine_types.label_printer")
    label_printer.LabelPrinterBaseDriver = LabelPrinterBaseDriver
    plugin = types.ModuleType("plugin")
    plugin.__path__ = []
    plugin.InvenTreePlugin = InvenTreePlugin
    mixins = types.ModuleType("plugin.mixins")
    mixins.MachineDriverMixin = MachineDriverMixin
    mixins.UserInterfaceMixin = UserInterfaceMixin
    for name, module in (
        ("machine", machine),
        ("machine.machine_types", machine_types),
        ("machine.machine_types.label_printer", label_printer),
        ("plugin", plugin),
        ("plugin.mixins", mixins),
    ):
        monkeypatch.setitem(sys.modules, name, module)
    yield
    sys.modules.pop("inventree_fichero_plugin.driver", None)
    sys.modules.pop("inventree_fichero_plugin.plugin", None)
