import re
from decimal import Decimal
from rapidfuzz.fuzz import token_set_ratio

def normalize(text):
    text=text.lower().replace('×','x').replace('"',' inch ')
    text=re.sub(r'(?<=\d)(?:inches|in)\b\.?',' inch',text)
    text=re.sub(r'\b(?:inches|in)\b\.?','inch',text)
    text=re.sub(r'(\d+)[ -]+(\d+)\s*/\s*([1-9]\d*)\s*inch\b',lambda m:format(Decimal(m[1])+Decimal(m[2])/Decimal(m[3]),'f')+' inch',text)
    text=re.sub(r'(\d+)\s*/\s*([1-9]\d*)\s*inch\b',lambda m:format(Decimal(m[1])/Decimal(m[2]),'f')+' inch',text)
    text=re.sub(r'(?<=\d)(?=inch\b)',' ',text)
    text=re.sub(r'(?<!\w)(\d+\.\d+)(?=\s*(?:inch|mm|cm|kg|kw|hp|sqmm)\b)',lambda m:format(Decimal(m[1]).normalize(),'f'),text)
    for a,b in {'brg':'bearing','pneu':'pneumatic','hyd':'hydraulic','assy':'assembly','ss':'stainless steel','ms':'mild steel','dia':'diameter','wldg':'welding','welding rod':'welding electrode'}.items():
        text=re.sub(r'\b'+a+r'\b',b,text)
    text=re.sub(r'\b(bearing|glove|cylinder|bolt|nut|washer|hose|valve)s\b',r'\1',text)
    text=re.sub(r'\b(urgent|repeat|as per sample|for maintenance)\b',' ',text)
    text=re.sub(r'(?<=\d)\s*x\s*(?=\d)','x',text)
    text=re.sub(r'[^a-z0-9./]+',' ',text)
    text=re.sub(r'(?<=\d)\s+(?=(?:rs|zz|mm|kg|gb|kw|hp|sqmm)\b)','',text)
    return re.sub(r'\s+',' ',text).strip()

def specs(text):
    return re.findall(r'\d+(?:\.\d+)?',normalize(text))

def model_tokens(text):
    return {t for t in normalize(text).split() if re.search(r'[a-z]',t) and re.search(r'\d',t)}

def subsequence(a,b):
    it=iter(b)
    return all(any(x==y for y in it) for x in a)

def resolve(code,description,uom,items):
    if code:
        canonical=code if code in items else next(iter(found)) if len(found:=[key for key in items if key.casefold()==code.casefold()])==1 else None
        return (canonical,{'method':'code','classification':'exact_master','confidence':1}) if canonical else ('NEW',{'method':'invalid_code','classification':'invalid_code','confidence':0,'error':'Unknown supplied item code'})
    query=normalize(description)
    if not query: return 'NEW',{'method':'empty','confidence':0,'error':'Description is required'}
    candidates=[];unit_conflicts=[]
    for key,item in items.items():
        target=normalize(item['description'])
        # Partial specifications remain candidates for clarification, never
        # evidence that a vaguely described catalog item is genuinely NEW.
        if not subsequence(specs(query),specs(target)): continue
        models=model_tokens(query);target_models=model_tokens(target)
        if not all(token in target_models or any(other.startswith(token) for other in target_models) for token in models):continue
        score=token_set_ratio(query,target)
        coverage=len(set(query.split())&set(target.split()))/max(1,len(set(target.split())))
        complete=specs(query)==specs(target) and coverage>=.6 and models<=target_models
        if uom and uom.upper()!=item['uom'].upper():
            if score>=88 and complete:unit_conflicts.append(key)
            continue
        candidates.append((score,key,complete))
    candidates.sort(key=lambda x:(-x[0],x[1]))
    evidence={'method':'normalized_fuzzy','candidates':[{'item_code':k,'score':round(s,2),'specifications_complete':complete} for s,k,complete in candidates[:4]]}
    if candidates and candidates[0][2] and candidates[0][0]>=88 and (len(candidates)<2 or candidates[0][0]-candidates[1][0]>=7):
        return candidates[0][1],dict(evidence,classification='equivalent_description',confidence=candidates[0][0]/100)
    if candidates and candidates[0][0]>=65:
        return 'NEW',dict(evidence,classification='ambiguous_catalog' if candidates[0][2] else 'partial_catalog',confidence=0,error='Ambiguous or incomplete item match; select a master item explicitly')
    if unit_conflicts:return 'NEW',dict(evidence,classification='unit_conflict',unit_conflict_candidates=unit_conflicts,confidence=0,error='Catalog specification matches but UoM differs; confirm the catalog unit before processing')
    return 'NEW',dict(evidence,classification='new_item',confidence=0)


def catalog_specifications(item):
    return item.get("investigation_specifications", {})


def mentioned_specifications(item, text):
    matches = {}
    for field, options in catalog_specifications(item).items():
        positive = []
        for option in options:
            token = re.escape(option)
            found = re.search(r"(?<![\w-])" + token + r"(?![\w-])", text, re.I)
            excluded = re.search(r"\b(?:not|exclude|without)\s+" + token + r"(?![\w-])", text, re.I)
            if found and not excluded:
                positive.append(option)
        if positive:
            matches[field] = positive
    return matches


def missing_specifications(item, confirmed):
    return {field: options for field, options in catalog_specifications(item).items()
            if confirmed.get(field) not in options}


def specification_description(description, confirmed):
    if not confirmed:
        return description
    return description + " · " + ", ".join(f"{field}: {value}" for field, value in confirmed.items())
