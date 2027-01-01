#!/usr/bin/env python3
"""Regression for the legacy CDuel aliases backed by upstream v2.0 tag storage."""
import test_export_tags as upstream

class CDuelTagCompatibility(upstream.ExportTags):
    def test_legacy_aliases_and_generic_equivalence(self):
        a, obj, _ = self.run_bob('part=box(1)|mat("steel")|tag(joint=255,mask=4294967295,mat_flag=1.35,emissive=0)\n')
        b, _, _ = self.run_bob('part=box(1)|mat("steel")|tag(node=[("joint",255),("mask",4294967295)],material=[("mat_flag",1.35),("emissive",0)])\n')
        self.assertEqual(a, b)
        node = self.nodes(obj)["part"]
        self.assertEqual(node["extras"], {"joint":255, "mask":4294967295})
        self.assertEqual(obj["materials"][self.material_index(obj, node)]["extras"], {"mat_flag":1.35, "emissive":0})

    def test_mixed_calls_and_overrides(self):
        script = """
_p=box(1)|tag(node=[("joint",5),("category","panel")],material=[("mat_flag",4),("finish","sealed")],joint=7,mat_flag=1.35,mask="old",emissive=0.2)
a=_p|mat("steel")|tag(mask=17)|tag(node=[("joint",3)],material=[("emissive",0)])
b=_p|move(2,0,0)|tag(joint=0)
"""
        _, obj, _ = self.run_bob(script)
        ns = self.nodes(obj)
        self.assertEqual(ns["a"]["extras"], {"joint":3,"category":"panel","mask":17})
        self.assertEqual(ns["b"]["extras"], {"joint":0,"category":"panel","mask":"old"})
        self.assertEqual(obj["materials"][self.material_index(obj,ns["a"])]["extras"], {"mat_flag":1.35,"finish":"sealed","emissive":0})
        self.assertEqual(obj["materials"][self.material_index(obj,ns["b"])]["extras"], {"mat_flag":1.35,"finish":"sealed","emissive":0.2})

    def test_legacy_instancing_and_merge(self):
        script = """
_p=box(1)|tag(joint=8,mask="decorative",mat_flag=2,emissive=0)
inst(_p,at=[(0,0,0),(2,0,0)],name="fixture")
other=box(1)|move(4,0,0)
last=box(1)|move(6,0,0)
"""
        _, obj, report = self.run_bob(script, flag="--merge")
        ns = self.nodes(obj)
        self.assertIn("merged", ns)
        for n in ("fixture_0","fixture_1"):
            self.assertEqual(ns[n]["extras"], {"joint":8,"mask":"decorative"})
            self.assertEqual(obj["materials"][self.material_index(obj,ns[n])]["extras"], {"mat_flag":2,"emissive":0})
        self.assertIn("tag", report)

    def test_legacy_material_dedupe_and_shader(self):
        script = """
_p=box(1)|mat(shader="checker",color=(0.2,0.3,0.4))|tag(joint=8,mat_flag=1,emissive=0)
a=_p
b=_p|move(2,0,0)|tag(joint=9)
c=_p|move(4,0,0)|tag(mat_flag=2)
"""
        _, obj, _ = self.run_bob(script)
        ns = self.nodes(obj)
        a,b,c = [self.material_index(obj,ns[n]) for n in ("a","b","c")]
        self.assertEqual(a,b)
        self.assertNotEqual(a,c)
        self.assertEqual(obj["materials"][a]["extras"]["mat_flag"],1)
        self.assertEqual(obj["materials"][a]["extras"]["emissive"],0)
        self.assertIn("bob_shader",obj["materials"][a]["extras"])

    def test_invalid_legacy_values(self):
        cases = {"joint":["-1","256","1.5",'"x"',"[]"],
                 "mask":["-1","4294967296","1.5","[]",'"'+'x'*1025+'"'],
                 "mat_flag":["-1","1e40",'"x"',"[]"],
                 "emissive":["-1","1e40",'"x"',"[]"]}
        for name, values in cases.items():
            for value in values:
                with self.subTest(name=name, value=value[:50]):
                    report=self.run_bob(f"a=box(1)|tag({name}={value})\n",succeed=False)
                    self.assertIn("tag", report)
                    self.assertIn(name, report)

if __name__=="__main__":
    import unittest
    unittest.main(verbosity=2)