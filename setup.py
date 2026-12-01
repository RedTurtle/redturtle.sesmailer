# Shim for tools that still need a setup.py (e.g. zc.buildout "develop").
# All the metadata lives in pyproject.toml.
try:
    from setuptools import setup
except ImportError:

    def setup(**kwargs):
        return 0


if __name__ == "__main__":
    setup()
