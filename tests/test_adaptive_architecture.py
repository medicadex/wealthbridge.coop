import unittest
import os
import re

class TestAdaptiveSingleAppArchitecture(unittest.TestCase):
    def setUp(self):
        base_dir = os.path.dirname(__file__)
        if not os.path.exists(os.path.join(base_dir, "index.html")):
            base_dir = os.path.dirname(base_dir)
        with open(os.path.join(base_dir, "index.html"), "r", encoding="utf-8") as f:
            self.html = f.read()
        with open(os.path.join(base_dir, "app.js"), "r", encoding="utf-8") as f:
            self.js = f.read()
        with open(os.path.join(base_dir, "styles.css"), "r", encoding="utf-8") as f:
            self.css = f.read()

    def test_mobile_bottom_nav_elements_exist(self):
        self.assertIn('id="mobile-bottom-nav"', self.html)
        self.assertIn('id="mobile-nav-home"', self.html)
        self.assertIn('id="mobile-nav-dues"', self.html)
        self.assertIn('id="mobile-nav-dues-badge"', self.html)
        self.assertIn('id="mobile-nav-health"', self.html)
        self.assertIn('id="mobile-nav-menu"', self.html)

    def test_mobile_drawer_elements_exist(self):
        self.assertIn('id="mobile-drawer"', self.html)
        self.assertIn('id="mobile-drawer-backdrop"', self.html)
        self.assertIn('id="mobile-drawer-exec-section"', self.html)
        self.assertIn('id="drawer-toggle-view-mode"', self.html)

    def test_topbar_view_toggle_exists(self):
        self.assertIn('id="btn-toggle-view-mode"', self.html)
        self.assertIn('id="topbar-dd-view-mode-title"', self.html)

    def test_adaptive_css_rules_present(self):
        self.assertIn('body[data-view-mode="lite"] #app-sidebar', self.css)
        self.assertIn('body[data-view-mode="lite"] #mobile-bottom-nav', self.css)
        self.assertIn('body[data-view-mode="full"] #mobile-bottom-nav', self.css)
        self.assertIn('.mobile-nav-btn.active', self.css)
        self.assertIn('#mobile-drawer.drawer-open', self.css)

    def test_adaptive_engine_js_methods_exist(self):
        required_fns = [
            "getEffectiveViewMode",
            "applyViewMode",
            "initAdaptiveViewMode",
            "toggleViewMode",
            "updateViewToggleButton",
            "openMobileDrawer",
            "closeMobileDrawer",
            "updateMobileBottomNavHighlight"
        ]
        for fn in required_fns:
            self.assertIn(f"function {fn}", self.js)
            self.assertIn(f"window.{fn} =", self.js)

    def test_cache_busting_versions(self):
        import re
        self.assertTrue(re.search(r"app\.js\?v=2026\d+", self.html), "app.js should have version query parameter")
        self.assertTrue(re.search(r"styles\.css\?v=2026\d+", self.html), "styles.css should have version query parameter")

if __name__ == "__main__":
    unittest.main()
