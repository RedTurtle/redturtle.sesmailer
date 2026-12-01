# Shim for tools that still need a setup.py (e.g. zc.buildout "develop").
# All the metadata lives in pyproject.toml. The classifiers are repeated here
# only because check-python-versions reads them from setup.py: keep them in
# sync with pyproject.toml.
try:
    from setuptools import setup
except ImportError:

    def setup(**kwargs):
        return 0


if __name__ == "__main__":
    setup(
        classifiers=[
            "Development Status :: 3 - Alpha",
            "Environment :: Web Environment",
            "Framework :: Plone",
            "Framework :: Plone :: 6.0",
            "Framework :: Plone :: 6.1",
            "Framework :: Plone :: Addon",
            "Operating System :: OS Independent",
            "Programming Language :: Python",
            "Programming Language :: Python :: 3.10",
            "Programming Language :: Python :: 3.11",
            "Programming Language :: Python :: 3.12",
            "Programming Language :: Python :: 3.13",
            "Programming Language :: Python :: 3.14",
        ]
    )
