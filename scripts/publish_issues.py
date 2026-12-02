#!/usr/bin/env python3
"""Publish the planning issues in ../issues/*.md to GitHub using the gh CLI.

Run on your own PC (uses your gh login):
    gh auth login
    gh auth refresh -s project          # only needed for the project board
    python scripts/publish_issues.py --repo hilals/nhl24-roster-tool --dry-run
    python scripts/publish_issues.py --repo hilals/nhl24-roster-tool

Safe to re-run: issues whose title already exists are skipped (their number is reused for links), and an existing
project with the same title is reused instead of creating another board.
Issue file format: a front-matter block (id, title, milestone, labels, depends) then a markdown body.
Inside bodies, {#NN} is replaced by the real GitHub issue number of plan item NN.
"""
import argparse, json, os, re, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ISSUES_DIR = os.path.join(HERE, '..', 'issues')
LABEL_COLORS = {'area': '1d76db', 'type': '5319e7', 'spike': 'fbca04', 'decision': 'd93f0b', 'legal': 'b60205',
                'docs': '0075ca', 'good-first-agent-task': '7057ff'}
MILESTONE_ORDER = ['M0 Foundations', 'M1 Multi-league core', 'M2 X-Factor and info UX', 'M3 League sync',
                   'M4 Editing quality of life', 'M5 Packaging and release']


def gh(*args, check=True, input=None):
    r = subprocess.run(['gh', *args], capture_output=True, text=True, encoding='utf-8', input=input)
    if check and r.returncode:
        raise RuntimeError('gh %s failed: %s' % (' '.join(args), (r.stderr or r.stdout).strip()))
    return r.stdout


def parse(path):
    txt = open(path, encoding='utf-8').read()
    m = re.match(r'---\n(.*?)\n---\n(.*)', txt, re.S)
    if not m: raise ValueError('no front matter: ' + path)
    meta = {}
    for line in m.group(1).splitlines():
        k, _, v = line.partition(':'); meta[k.strip()] = v.strip()
    meta['labels'] = [x.strip() for x in meta.get('labels', '').split(',') if x.strip()]
    meta['depends'] = [x.strip() for x in meta.get('depends', '').split(',') if x.strip()]
    meta['body'] = m.group(2).strip()
    return meta


def render(it, nums):
    def sub(mm):
        n = nums.get(mm.group(1))
        return ('#%d' % n) if n else 'plan item %s' % mm.group(1)
    body = re.sub(r'\{#(\d+)\}', sub, it['body'])
    if it['depends']:
        deps = ', '.join(('#%d' % nums[d]) if d in nums else 'plan item ' + d for d in it['depends'])
        body += '\n\n---\n**Depends on:** ' + deps
    body += '\n\n_Plan item %s. Read `AGENTS.md` and `ROADMAP.md` before starting._' % it['id']
    return body


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--repo', required=True)
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--no-project', action='store_true')
    ap.add_argument('--project-title', default='NHL24 Roster Tool Roadmap')
    a = ap.parse_args()

    items = sorted((parse(os.path.join(ISSUES_DIR, f)) for f in os.listdir(ISSUES_DIR) if f.endswith('.md') and f[:2].isdigit()), key=lambda x: x['id'])
    ids = {i['id'] for i in items}
    for i in items:
        for d in i['depends']:
            if d not in ids: sys.exit('issue %s depends on unknown %s' % (i['id'], d))
    print('%d issues parsed from %s' % (len(items), os.path.normpath(ISSUES_DIR)))
    if a.dry_run:
        for i in items:
            print('  [%s] %-4s %s  <%s>  labels=%s  deps=%s' % (i['milestone'][:2], i['id'], i['title'], i['milestone'], ','.join(i['labels']), ','.join(i['depends']) or '-'))
        print('\nDry run only. Nothing was sent to GitHub.')
        return

    gh('auth', 'status')
    repo = a.repo
    # labels
    for lab in sorted({l for i in items for l in i['labels']}):
        color = LABEL_COLORS.get(lab.split(':')[0], 'ededed')
        gh('label', 'create', lab, '--repo', repo, '--color', color, '--force')
    print('labels ok')
    # milestones
    have = {m['title']: m['number'] for m in json.loads(gh('api', 'repos/%s/milestones?state=all&per_page=100' % repo))}
    for t in MILESTONE_ORDER:
        if t not in have:
            have[t] = json.loads(gh('api', 'repos/%s/milestones' % repo, '-f', 'title=' + t))['number']
    print('milestones ok')
    # existing issues (by title)
    existing = {x['title']: x for x in json.loads(gh('issue', 'list', '--repo', repo, '--state', 'all', '--limit', '500', '--json', 'number,title,url'))}
    nums, urls = {}, {}
    for i in items:
        if i['title'] in existing:
            nums[i['id']] = existing[i['title']]['number']; urls[i['id']] = existing[i['title']]['url']
    # create (two passes so forward references resolve)
    created = []
    for i in items:
        if i['id'] in nums: print('skip (exists) #%d %s' % (nums[i['id']], i['title'])); continue
        with tempfile.NamedTemporaryFile('w', suffix='.md', delete=False, encoding='utf-8') as f:
            f.write(render(i, nums)); tmp = f.name
        args = ['issue', 'create', '--repo', repo, '--title', i['title'], '--body-file', tmp, '--milestone', i['milestone']]
        for l in i['labels']: args += ['--label', l]
        url = gh(*args).strip().splitlines()[-1]
        os.unlink(tmp)
        nums[i['id']] = int(url.rsplit('/', 1)[1]); urls[i['id']] = url; created.append(i)
        print('created #%d %s' % (nums[i['id']], i['title']))
    for i in created:      # second pass: fill references to later issues
        with tempfile.NamedTemporaryFile('w', suffix='.md', delete=False, encoding='utf-8') as f:
            f.write(render(i, nums)); tmp = f.name
        gh('issue', 'edit', str(nums[i['id']]), '--repo', repo, '--body-file', tmp); os.unlink(tmp)
    print('issue links resolved')
    # project board (optional)
    if not a.no_project:
        try:
            owner = repo.split('/')[0]
            # reuse a project with the same title: re-running used to create a duplicate board each time
            have = [x for x in json.loads(gh('project', 'list', '--owner', owner, '--limit', '100', '--format', 'json'))['projects']
                    if x['title'] == a.project_title and not x.get('closed')]
            if have:
                pr = min(have, key=lambda x: x['number']); print('reusing project #%d' % pr['number'])
            else:
                pr = json.loads(gh('project', 'create', '--owner', owner, '--title', a.project_title, '--format', 'json'))
            for i in items:
                gh('project', 'item-add', str(pr['number']), '--owner', owner, '--url', urls[i['id']])
            gh('project', 'link', str(pr['number']), '--owner', owner, '--repo', repo, check=False)
            print('project board: ' + pr.get('url', '#%s' % pr['number']))
        except RuntimeError as e:
            print('PROJECT BOARD SKIPPED: %s\nRun `gh auth refresh -s project` and re-run (existing issues are reused).' % e)
    print('done: %d issues (%d new)' % (len(items), len(created)))


if __name__ == '__main__':
    main()
