#!/usr/bin/env python3
"""Independent structural/netlist test for the UNO light-show schematic (no hardware claim)."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from generate_uno_shield import parse, children, one

p=Path(sys.argv[1])
s=parse(p.read_text())
assert s[0]=='kicad_sch', 'not KiCad schematic'
lib=one(s,'lib_symbols'); defs={x[1] for x in children(lib,'symbol')}
inst=children(s,'symbol'); wires=children(s,'wire'); labels=children(s,'label')
assert len(defs)>=10 and len(inst)>=16 and len(wires)>=25 and len(labels)>=20, (len(defs),len(inst),len(wires),len(labels))
refs={one(x,'property')[2]:x for x in inst}
needed={'J1','J2','J3','J4','J5','J6','BZ1','Q1','R1','R2','R3','D1','C1'}
assert needed<=refs.keys(),needed-refs.keys()
assert all(one(x,'lib_id')[1] in defs for x in inst),'missing embedded library symbol'
def prop(ref,key):return next(x[2] for x in children(refs[ref],'property') if x[1]==key)
assert 'C409842' in prop('BZ1','Value') and prop('Q1','Value')=='PN2222A'
assert prop('R1','Value')=='330R' and prop('R2','Value')=='270R' and prop('R3','Value')=='10k'
assert prop('J1','Footprint')=='UNO_Light_Show:Wire_20AWG_1x03_P2.54mm'
assert all(prop(ref,'Footprint') for ref in needed)
fp=(p.parent/'UNO_Light_Show.pretty'/'Wire_20AWG_1x03_P2.54mm.kicad_mod').read_text()
assert all(f'(pad "{i}" thru_hole' in fp for i in '123') and fp.count('(drill 1.40)')==3
with tempfile.TemporaryDirectory(prefix='uno-sch-',dir='/tmp/opencode') as td:
    out=Path(td); xml=out/'check.xml'
    subprocess.run(['kicad-cli','sch','export','netlist','--format','kicadxml','-o',str(xml),str(p)],check=True)
    root=ET.parse(xml).getroot(); comps={x.attrib['ref']:x for x in root.findall('./components/comp')}
    assert needed<=comps.keys(),needed-comps.keys()
    nets={n.attrib['name']:{(x.attrib['ref'],x.attrib['pin']) for x in n.findall('node')} for n in root.findall('./nets/net')}
    checks={
        '+5V':{('J4','5'),('BZ1','1'),('D1','1')},
        'GND':{('J4','6'),('J4','7'),('J1','3'),('J6','2'),('Q1','1'),('R3','2'),('C1','2')},
        '/UNO_D6':{('J2','7'),('R1','1')},
        '/LED_DATA':{('R1','2'),('J1','2')},
        '/UNO_D9':{('J3','2'),('R2','1')},
        '/BUZZ_BASE':{('R2','2'),('Q1','2'),('R3','1')},
        '/BUZZ_LOW':{('Q1','3'),('BZ1','2'),('D1','2')},
        '/LED_5V_EXT':{('J6','1'),('J1','1'),('C1','1')},
    }
    for net,nodes in checks.items():
        assert nets.get(net)==nodes, f'{net}: expected {nodes}, got {nets.get(net)}'
    assert len(set().union(*checks.values()))==sum(map(len,checks.values())),'net short detected'
    subprocess.run(['kicad-cli','sch','export','svg','-o',str(out),str(p)],check=True,stdout=subprocess.DEVNULL)
    svg=ET.parse(out/(p.stem+'.svg')).getroot()
    desc={x.text for x in svg.iter('{http://www.w3.org/2000/svg}desc')}
    assert {'J1','BZ1','Q1','R1','R2','D1'}<=desc, 'render lacks expected components'
    print(json.dumps({'library_definitions':len(defs),'component_instances':len(inst),'wires':len(wires),'labels':len(labels),'connected_nets_checked':len(checks),'svg_viewBox':svg.attrib.get('viewBox'),'netlist_export':'pass','svg_export':'pass'},sort_keys=True))
