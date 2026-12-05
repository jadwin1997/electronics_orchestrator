#!/usr/bin/env python3
"""Reusable KiCad 9 schematic generator; run by electrical artifact owner only.

Library geometry/pin names are read from installed KiCad symbols, not approximated.
"""
import copy
import json
from pathlib import Path
import re
import sys
import uuid

ROOT = Path('/usr/share/kicad/symbols')
def uid(): return str(uuid.uuid4())
def quote(s): return json.dumps(str(s), ensure_ascii=False)
def parse(text):
    tokens = re.findall(r'"(?:\\.|[^"\\])*"|[^\s()]+|[()]', text)
    def rec(i):
        if tokens[i] != '(':
            t=tokens[i]
            return (json.loads(t) if t.startswith('"') else t), i+1
        a=[]; i+=1
        while tokens[i] != ')':
            v,i=rec(i); a.append(v)
        return a,i+1
    result,n=rec(0)
    if n!=len(tokens): raise ValueError('trailing tokens')
    return result

def dump(node, first=False):
    if isinstance(node,list): return '('+' '.join((quote(v) if i==1 and node[0] in ('page','rev','number') else dump(v,i==0)) for i,v in enumerate(node))+')'
    if first or re.fullmatch(r'-?[0-9]+(?:\.[0-9]+)?',str(node)) or node in ('yes','no','~','default','none','background','outline','input','output','bidirectional','passive','power_in','power_out','open_collector','open_emitter','line','clock','inverted','inverted_clock','non_logic','tri_state','unspecified','hidden','left','right','top','bottom','center','italic','bold'):
        return str(node)
    return quote(node)

def children(n,key): return [x for x in n if isinstance(x,list) and x and x[0]==key]
def one(n,key): return children(n,key)[0]
def load(lib,name):
    path=ROOT/(lib+'.kicad_sym')
    syms=parse(path.read_text())
    entry=next((s for s in children(syms,'symbol') if s[1]==name),None)
    if entry is None: raise ValueError(f'missing {lib}:{name}')
    entry=copy.deepcopy(entry)
    ex=children(entry,'extends')
    if ex:
        base=load(lib,ex[0][1])[0]
        entry=[x for x in entry if not isinstance(x,list) or x[0]!='extends']
        for key in ('pin_names','pin_numbers','exclude_from_sim','in_bom','on_board'):
            if not children(entry,key):entry.extend(copy.deepcopy(children(base,key)))
        for sub in children(base,'symbol'):
            v=copy.deepcopy(sub); v[1]=v[1].replace(base[1].split(':')[-1]+'_',name+'_',1); entry.append(v)
    entry[1]=lib+':'+name
    return entry,lib+':'+name

project='shield'; rootid=uid(); libs={}; placed=[]; wires=[]; labels=[]; ncs=[]; cache={}
def register(lib,name):
    key=lib+':'+name
    if key not in libs:libs[key]=load(lib,name)[0]
    return libs[key]
def pins(entry):
    out=[]
    for section in children(entry,'symbol'):
        for pin in children(section,'pin'):
            out.append((one(pin,'number')[1], one(pin,'name')[1], one(pin,'at')[1:]))
    return out

def place(lib,name,ref,x,y,value=None,footprint=None):
    x=round(x/1.27)*1.27; y=round(y/1.27)*1.27
    e=register(lib,name); value=value or name
    fp=footprint if footprint is not None else next((p[2] for p in children(e,'property') if p[1]=='Footprint'),'')
    props=' '.join(f'(property {quote(k)} {quote(v)} (at {x+5.08:.4f} {y+dy:.4f} 0) (effects (font (size 1.27 1.27))'+(' (hide yes)' if k in ('Footprint','Datasheet') else '')+'))' for k,v,dy in [('Reference',ref,-3.81),('Value',value,-1.27),('Footprint',fp,1.27),('Datasheet','',2.54)])
    pinblocks=' '.join(f'(pin {quote(n)} (uuid {quote(uid())}))' for n,_,_ in pins(e))
    inst=f'(symbol (lib_id {quote(lib+":"+name)}) (at {x} {y} 0) (unit 1) (exclude_from_sim no) (in_bom yes) (on_board yes) (dnp no) (uuid {quote(uid())}) {props} {pinblocks} (instances (project {quote(project)} (path "/{rootid}" (reference {quote(ref)}) (unit 1)))))'
    placed.append(inst)
    cache[ref]={str(n):(x+float(p[0]),y-float(p[1]),int(float(p[2])),nm) for n,nm,p in pins(e)}
    return cache[ref]
def fmt(v):return f'{v:.4f}'
def wire(x1,y1,x2,y2):
    if abs(x1-x2)+abs(y1-y2)<0.001:return
    wires.append(f'(wire (pts (xy {fmt(x1)} {fmt(y1)}) (xy {fmt(x2)} {fmt(y2)})) (stroke (width 0) (type default)) (uuid {quote(uid())}))')
def net(ref,n,label):
    x,y,a,_=cache[ref][str(n)]
    dx,dy={0:(-5.08,0),90:(0,5.08),180:(5.08,0),270:(0,-5.08)}[a]
    xx,yy=x+dx,y+dy;wire(x,y,xx,yy)
    labels.append(f'(label {quote(label)} (at {fmt(xx)} {fmt(yy)} 0) (effects (font (size 1.27 1.27)) (justify left bottom)) (uuid {quote(uid())}))')
def unused(ref,except_pins):
    for n,(x,y,_,_) in cache[ref].items():
        if n not in except_pins:ncs.append(f'(no_connect (at {fmt(x)} {fmt(y)}) (uuid {quote(uid())}))')

# Physical headers J2-5 are shield stacking pins, NOT an Arduino UNO footprint.
# J2 pins 1..8 = D0..D7, J3 pins 1..10 = D8..D13,GND,AREF,SDA,SCL.
# J4 pins 1..8 = IOREF, NC, RESET, 3V3, +5V, GND, GND, VIN.
# J5 pins 1..6 = A0..A5. Positions on PCB must match actual UNO R3 template.
for ref,name,x,y,fp in [('J2','Conn_01x08',45,57,'Connector_PinHeader_2.54mm:PinHeader_1x08_P2.54mm_Vertical'),('J3','Conn_01x10',45,108,'Connector_PinHeader_2.54mm:PinHeader_1x10_P2.54mm_Vertical'),('J4','Conn_01x08',45,160,'Connector_PinHeader_2.54mm:PinHeader_1x08_P2.54mm_Vertical'),('J5','Conn_01x06',45,203,'Connector_PinHeader_2.54mm:PinHeader_1x06_P2.54mm_Vertical')]:
    place('Connector_Generic',name,ref,x,y,'UNO_R3_'+ref,fp)
for ref,assign in {'J2':{'7':'UNO_D6'},'J3':{'2':'UNO_D9'},'J4':{'5':'+5V','6':'GND','7':'GND'}}.items():
    for n,label in assign.items():net(ref,n,label)
    unused(ref,assign)
unused('J5',{})
place('Connector_Generic','Conn_01x03','J1',205,75,'LED_STRIP: 5V DATA GND','UNO_Light_Show:Wire_20AWG_1x03_P2.54mm')
for n,l in [('1','LED_5V_EXT'),('2','LED_DATA'),('3','GND')]:net('J1',n,l)
place('Connector_Generic','Conn_01x02','J6',205,108,'LED_SUPPLY_5V','Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical')
for n,l in [('1','LED_5V_EXT'),('2','GND')]:net('J6',n,l)
place('Device','R','R1',133,73,'330R','Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P10.16mm_Horizontal')
for n,l in [('1','UNO_D6'),('2','LED_DATA')]:net('R1',n,l)
place('Device','R','R2',105,121,'270R','Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P10.16mm_Horizontal')
for n,l in [('1','UNO_D9'),('2','BUZZ_BASE')]:net('R2',n,l)
place('Device','R','R3',162,162,'10k','Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P10.16mm_Horizontal')
for n,l in [('1','BUZZ_BASE'),('2','GND')]:net('R3',n,l)
place('Transistor_BJT','Q_NPN_EBC','Q1',150,121,'PN2222A','Package_TO_SOT_THT:TO-92_Inline')
# e=1 b=2 c=3 according to library and onsemi PN2222A; compare datasheet before hardware.
for n,l in [('1','GND'),('2','BUZZ_BASE'),('3','BUZZ_LOW')]:net('Q1',n,l)
place('Device','Buzzer','BZ1',203,150,'YS-MBZ12085C05R42 (C409842)','Buzzer_Beeper:Buzzer_12x9.5RM7.6')
for n,l in [('1','+5V'),('2','BUZZ_LOW')]:net('BZ1',n,l)
place('Device','D','D1',194,177,'1N4148','Diode_THT:D_DO-35_SOD27_P7.62mm_Horizontal')
# Device:D cathode pin 1, anode pin 2.
for n,l in [('1','+5V'),('2','BUZZ_LOW')]:net('D1',n,l)
place('Device','C_Polarized','C1',180,63,'1000uF/10V','Capacitor_THT:CP_Radial_D10.0mm_P5.00mm')
for n,l in [('1','LED_5V_EXT'),('2','GND')]:net('C1',n,l)
# Explicit power symbols on each rail; labels on wires also make external-vs-UNO 5V separation obvious.
for ref,name,x,y,label in [('#PWR01','+5V',98,42,'+5V'),('#PWR02','GND',98,57,'GND')]:
    place('power',name,ref,x,y,name,'')
    net(ref,'1',label)
# Power flag records USB/module-sourced 5V, and externally supplied 5V, for ERC.
for ref,x,y,label in [('#FLG01',118,42,'+5V'),('#FLG02',118,57,'LED_5V_EXT'),('#FLG03',118,72,'GND')]:
    place('power','PWR_FLAG',ref,x,y,'PWR_FLAG','')
    net(ref,'1',label)
text=''.join(' '+s for s in placed+wires+labels+ncs)
sheet=f'(kicad_sch (version 20250114) (generator "eeschema") (uuid "{rootid}") (paper "A4") (title_block (title "UNO R3 Light Show Shield") (rev "2")) (lib_symbols '+ ' '.join(dump(s) for s in libs.values())+')'+text+' (embedded_fonts no) (sheet_instances (path "/" (page "1"))))\n'
if __name__=='__main__':
    target=Path(sys.argv[1])
    target.write_text(sheet)
    table='(sym_lib_table (version 7)\n' + ''.join(f' (lib (name {quote(lib)})(type "KiCad")(uri "{ROOT/lib}.kicad_sym")(options "")(descr ""))\n' for lib in sorted(set(x.split(':')[0] for x in libs))) + ')\n'
    (target.parent/'sym-lib-table').write_text(table)
    fpdir=target.parent/'UNO_Light_Show.pretty'; fpdir.mkdir(exist_ok=True)
    (target.parent/'fp-lib-table').write_text('(fp_lib_table (lib (name "UNO_Light_Show")(type "KiCad")(uri "${KIPRJMOD}/UNO_Light_Show.pretty")(options "")(descr "20 AWG wire pads")))\n')
    footprint='(footprint "Wire_20AWG_1x03_P2.54mm" (version 20240108) (generator pcbnew) (layer "F.Cu")\n (descr "3 solder-wire holes; 20 AWG strand bundle MUST be measured before assembly")\n (attr through_hole)\n (fp_text reference "REF**" (at 2.54 -3.3) (layer "F.SilkS") (effects (font (size 1 1) (thickness 0.15))))\n (fp_text value "Wire_20AWG_1x03_P2.54mm" (at 2.54 3.3) (layer "F.Fab") (effects (font (size 1 1) (thickness 0.15))))\n (fp_rect (start -1.22 -1.25) (end 6.3 1.25) (stroke (width 0.12) (type default)) (fill none) (layer "F.SilkS"))\n (pad "1" thru_hole rect (at 0 0) (size 2.30 2.30) (drill 1.40) (layers "*.Cu" "*.Mask"))\n (pad "2" thru_hole circle (at 2.54 0) (size 2.30 2.30) (drill 1.40) (layers "*.Cu" "*.Mask"))\n (pad "3" thru_hole circle (at 5.08 0) (size 2.30 2.30) (drill 1.40) (layers "*.Cu" "*.Mask")))\n'
    (fpdir/'Wire_20AWG_1x03_P2.54mm.kicad_mod').write_text(footprint)
    print(f'generated {target}: {len(placed)} symbols {len(wires)} wires {len(labels)} net labels')
