import json,sys
def offers(path):
    t=json.load(open(path))[0]['text']; s=t[t.index('{"betOffers":[')+14:]
    dec=json.JSONDecoder(); i=0; out=[]
    while i<len(s):
        try: o,j=dec.raw_decode(s,i)
        except Exception: break
        out.append(o); i=j
        while i<len(s) and s[i] in ', ': i+=1
    return out
for p in sys.argv[1:]:
    for o in offers(p):
        crit=o['criterion']['label']
        outs=' | '.join(f"{x.get('participant','')} {x['label']} {x.get('line',0)/1000 if 'line' in x else ''} @{x.get('odds',0)/1000}" for x in o['outcomes'])
        print(f"{o['eventId']} [{o['betOfferType']['id']}] {crit}: {outs}")
