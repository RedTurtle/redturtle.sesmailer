from plone.app.testing import applyProfile
from plone.app.testing import FunctionalTesting
from plone.app.testing import IntegrationTesting
from plone.app.testing import PLONE_FIXTURE
from plone.app.testing import PloneSandboxLayer

import redturtle.sesmailer


class Layer(PloneSandboxLayer):
    defaultBases = (PLONE_FIXTURE,)

    def setUpZope(self, app, configurationContext):
        # The z3c.autoinclude feature is disabled in the Plone fixture base
        # layer, so load the ZCML explicitly.
        self.loadZCML(package=redturtle.sesmailer)

    def setUpPloneSite(self, portal):
        applyProfile(portal, "redturtle.sesmailer:default")


FIXTURE = Layer()

INTEGRATION_TESTING = IntegrationTesting(
    bases=(FIXTURE,),
    name="Redturtle.SesmailerLayer:IntegrationTesting",
)


FUNCTIONAL_TESTING = FunctionalTesting(
    bases=(FIXTURE,),
    name="Redturtle.SesmailerLayer:FunctionalTesting",
)
