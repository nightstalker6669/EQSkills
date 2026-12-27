"""Build EQSkills from its Chrome-verified Allakhazam directory capture."""
from collections import Counter, defaultdict
from hashlib import sha256
from html import escape
import json
from pathlib import Path
import re

from graphify.export import to_json
import networkx as nx

ROOT = Path(__file__).resolve().parent
HOST = 'https://everquest.allakhazam.com'
SOURCE = HOST + '/db/skills'
GROUPS = {
    'Tradeskills': ('Alchemy|Baking|Blacksmithing|Brewing|Fishing|Fletching|Jewelry Making|'
                    'Make Poison|Pottery|Research|Tailoring|Tinkering'),
    'Combat and weapons': ('1H Blunt|1H Piercing|1H Slashing|2H Blunt|2H Piercing|2H Slashing|'
                           'Archery|Backstab|Bash|Block|Defense|Disarm|Dodge|Double Attack|Dual Wield|'
                           'Eagle Strike|Flying Kick|Frenzy|Hand to Hand|Kick|Offense|Parry|Piercing|'
                           'Riposte|Round Kick|Taunt|Throwing|Tiger Claw|Triple Attack|Fist of Wu|Dragon Punch'),
    'Utility and movement': ('Alcohol Tolerance|Apply Poison|Begging|Bind Wound|Disarm Traps|Feign Death|'
                             'Forage|Hide|Intimidation|Mend|Pick Lock|Pick Pockets|Safe Fall|Sense Heading|'
                             'Sense Traps|Sneak|Swimming|Tracking'),
    'Casting and instruments': ('Abjuration|Alteration|Brass Instruments|Channeling|Conjuration|Divination|'
                                'Evocation|Meditate|Percussion Instruments|Singing|Specialize Abjure|'
                                'Specialize Alteration|Specialize Conjuration|Specialize Divination|'
                                'Specialize Evocation|Stringed Instruments|Wind Instruments'),
}
CATEGORY = {skill: group for group, skills in GROUPS.items() for skill in skills.split('|')}
OTHER = 'Other directory entries'


def write_json(name, data):
    (ROOT / name).write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n')


def main():
    data = json.loads((ROOT / 'allakhazam-capture.json').read_text())
    assert data['url'] == SOURCE and data['title'] == 'Skill Strategy Discussions'
    entries = {}
    names = defaultdict(list)
    for name, url in data['entries']:
        skill_id = int(re.fullmatch(re.escape(HOST) + r'/db/skill/(\d+)', url)[1])
        assert name.strip() and skill_id not in entries, (name, url)
        entries[skill_id] = dict(id=skill_id, name=name, url=url, group=CATEGORY.get(name, OTHER))
        names[name.casefold()].append(skill_id)
    assert len(entries) == 734
    samples = {entry['name']: entry['url'] for entry in data['verifiedProfiles']}
    assert samples == {name: entries[skill_id]['url'] for name, skill_id in
                       (('Fishing',15), ('Sneak',31), ('Bash',75))}

    graph = nx.DiGraph()
    graph.add_node('directory', label='Allakhazam Skill Strategy Discussions', file_type='document',
                   entity_type='skill_directory', source_file=SOURCE, source_url=SOURCE)
    ids = defaultdict(list)
    ids['Source'].append('directory')
    for entry in entries.values():
        ident = f"skill_{entry['id']}"
        ids[entry['group']].append(ident)
        graph.add_node(ident, label=entry['name'], external_id=entry['id'], file_type='concept',
                       entity_type='allakhazam_skill_entry', browse_category=entry['group'],
                       source_file=SOURCE, source_url=entry['url'])
        graph.add_edge('directory', ident, relation='lists_skill', confidence='EXTRACTED',
                       confidence_score=1.0, weight=1.0, source_file=SOURCE, source_url=SOURCE)
    groups = dict(enumerate(ids.values()))
    assert to_json(graph, groups, str(ROOT / 'graph.json'), community_labels=dict(enumerate(ids)))
    readback = json.loads((ROOT / 'graph.json').read_text())
    assert len(readback['nodes']) == 735 and len(readback['links']) == 734
    assert {node['external_id'] for node in readback['nodes'] if 'external_id' in node} == entries.keys()
    assert {edge['target'] for edge in readback['links']} == {f'skill_{key}' for key in entries}
    payload = json.dumps(list(entries.values()), ensure_ascii=False, separators=(',', ':')).replace('<','\\u003c')
    (ROOT / 'graph.html').write_text((ROOT / 'viewer.html.in').read_text().replace('__SKILLS__',payload))

    lines = ['# EQSkills directory', '', 'Skill names and IDs from Allakhazam’s public [Skill Strategy Discussions](' + SOURCE + ').', '',
             '| Skill | Allakhazam ID | Browse category |', '| --- | ---: | --- |']
    for entry in entries.values():
        label = escape(entry['name']).replace('|', '&#124;').replace('[', '&#91;').replace(']', '&#93;')
        lines.append(f"| [{label}]({entry['url']}) | {entry['id']} | {entry['group']} |")
    (ROOT / 'SKILLS.md').write_text('\n'.join(lines)+'\n')
    (ROOT / 'README.md').write_text(
        '# EQSkills\n\n'
        '[Search the offline map](graph.html) · [Browse the complete Markdown directory](SKILLS.md) · '
        '[Graphify data](graph.json) · [Verification](VERIFICATION.json)\n\n'
        'EQSkills indexes all 734 entries in the captured Allakhazam Skill Strategy Discussions directory. '
        'Search by skill name or Allakhazam ID, and filter by browse category. '
        'The directory includes core skills and alternate advancement entries. '
        'Browse categories are editorial labels for common skills. Other entries retain their exact directory names and source links. '
        'Entries with the same name retain separate Allakhazam IDs. Class training levels and caps are outside this directory capture.\n\n'
        '[Allakhazam source directory](' + SOURCE + ')\n\n'
        'Run `python build.py` with Graphify installed to rebuild the reference from the retained Chrome capture.\n')
    tallies = Counter(e['group'] for e in entries.values())
    write_json('VERIFICATION.json', dict(
        status='directory_verified', source=SOURCE, chrome_entries=len(data['entries']), mapped_entries=len(entries),
        missing_entries=0, profile_checks=samples,
        repeated_names={entries[a[0]]['name']:a for a in names.values() if len(a)>1},
        browse_category_counts=dict(tallies), graph_nodes=len(readback['nodes']), graph_edges=len(readback['links']),
        hashes={name:sha256((ROOT / name).read_bytes()).hexdigest() for name in
                ('allakhazam-capture.json','graph.json','graph.html','SKILLS.md','README.md')}))
    print(len(entries), dict(tallies), samples)


if __name__ == '__main__':
    main()
