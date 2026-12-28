def classFactory(iface):
    # Sprache vor dem Import der übrigen Module setzen: Texte auf Modulebene
    # werden beim Import übersetzt (kit/i18n.py)
    from qgis.core import QgsApplication

    from .kit import i18n

    i18n.set_language(QgsApplication.locale())
    from .plugin import RibbonPlugin

    return RibbonPlugin(iface)
