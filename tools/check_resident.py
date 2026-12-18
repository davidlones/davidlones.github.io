"""Offline desktop exercise. Every request is intercepted, including public writes."""
import io
import json
import wave
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright, expect

from check_orb import SITE, ARTICLE


def check(browser, width, height, native):
    page = browser.new_page(viewport=dict(width=width, height=height), has_touch=width < 800,
                            reduced_motion='reduce')
    page.set_default_timeout(4000)
    errors, posts, attachments, jobs, calls = [], [], [], [], []
    page.on('pageerror', lambda e: errors.append(str(e)))
    if native:
        page.add_init_script('window.tools = {}; document.modelContext = {registerTool(t){tools[t.name]=t}}')
    job_id = 'a' * 48
    buf = io.BytesIO()
    with wave.open(buf, 'wb') as audio:
        audio.setparams((1, 2, 8000, 0, 'NONE', ''))
        audio.writeframes(b'\x00\x00' * 19200)

    def intercept(route):
        req = route.request
        path = urlsplit(req.url).path
        calls.append((req.method, path))

        def reply(data, status=200):
            route.fulfill(status=status, content_type='application/json', body=json.dumps(data))
        if path == '/gui':
            return route.fulfill(path=str(SITE / 'index.html'), content_type='text/html')
        if path in ['/assets/hue-visualizer.js', '/assets/sol-resident.js', '/assets/sol-root-webmcp.js']:
            return route.fulfill(path=str(SITE / path[1:]))
        if path == '/' + ARTICLE:
            return route.fulfill(content_type='text/html', body='<title>Demo</title><article><p>Example selection</p></article>')
        if path == '/assets/sol-root-api.json':
            return reply(dict(mcp={}, operations=[dict(name='chatHealth', read=True, method='GET', path='/api/chat/health'),
                                          dict(name='unsafe', read=True, method='GET', path='/fake-write'),
                                          dict(name='submitDemo',read=False,method='POST',path='/demo',schema=dict(type='object',properties=dict(message=dict(type='string'))))]))
        if path == '/api/mcp/sol' and req.method == 'POST':
            return reply(dict(result=dict(tools=[dict(name='listRooms', annotations=dict(readOnlyHint=True))])))
        if path == '/api/chat/health':
            return reply(dict(ok=True, internal='Do not display'))
        if path == '/api/chat':
            d = req.post_data_json
            if d.get('persist') is False:
                attachments.append(d)
            return reply(dict(message='Reviewed', public_orb=True, grounded=True, persisted=False, page_context_applied=bool(d.get('page_context')),
                              image_count=len(d.get('images',[])),retrieval=dict(grounding_mode='multimodal' if d.get('images') else 'page_context')))
        if path == '/api/knowledge/query':
            if 'fail' in req.url:
                return reply({}, 503)
            return reply(dict(warning='transcript_semantic_unavailable', results=[dict(text='Example result')]))
        if path == '/api/logbook/rooms':
            return reply(dict(rooms=[dict(room='sandbox', visibility='public', permissions=dict(read=True, post=True)),
                                     dict(room='owner', visibility='private', permissions=dict(read=True))]))
        if path == '/api/logbook/rooms/sandbox/messages':
            if req.method == 'POST':
                posts.append(req.post_data_json)
                return reply(dict(ok=True, message=dict(id=7, **posts[-1])), 201)
            return reply(dict(messages=[dict(name='visitor',created_at='today',message='<img onerror=alert(1)>')]))
        if path == '/v1/audio/voices':
            return reply(dict(voices=[dict(id='formant-us',description='US',access='public'),
                                      dict(id='secret',description='No',access='private')]))
        if path == '/v1/audio/jobs':
            jobs.append(req.post_data_json)
            return reply(dict(id=job_id,status='queued'),202)
        if path == '/v1/audio/jobs/' + job_id:
            return reply(dict(id=job_id,status='completed'))
        if path.endswith('/audio'):
            return route.fulfill(content_type='audio/wav',body=buf.getvalue())
        if path.startswith('/api/'):
            return reply(dict(messages=[]))
        route.abort()

    page.route('**/*',intercept)
    page.goto('https://sol.system42.one/gui?assistant=open&i=' + ARTICLE)
    loc = lambda name: page.locator('#orb-' + name)
    mode = lambda name: loc('mode').select_option(name)
    expect(page.locator('#assistant-status')).to_have_text('Page context ready')
    if native:
        page.wait_for_function('!!window.tools.submitDemo')
        assert page.evaluate('!!window.tools.listSolOrbActions')
        page.once('dialog', lambda d:d.dismiss())
        refused = page.evaluate('''async () => {
            try { await tools.submitDemo.execute({message:'demo'}) } catch(e) { return e.message }
        }''')
        assert 'Cancelled' in refused and ('POST','/demo') not in calls
    page.locator('iframe.doc-frame').first.evaluate("""frame => {
        const doc=frame.contentDocument, r=doc.createRange();
        r.selectNodeContents(doc.querySelector('p')); doc.getSelection().addRange(r)
    }""")
    loc('tools-toggle').click()
    expect(loc('selection')).to_be_enabled()
    win = page.locator('.win95-window:visible').first
    wid = win.get_attribute('id')
    loc('scope').select_option(wid)
    win.locator('[data-action=minimize]').first.evaluate('e=>e.click()')
    expect(loc('scope')).to_have_value('')
    expect(page.locator('#assistant-read-page')).to_be_disabled()
    page.locator('.task-button[data-window="'+wid+'"]').evaluate('e=>e.click()')
    expect(page.locator('#assistant-read-page')).to_be_enabled()
    loc('scope').select_option('desktop')
    expect(page.locator('#assistant-read-page')).to_be_disabled()
    loc('scope').select_option('')
    expect(page.locator('#assistant-read-page')).to_be_enabled()
    mode('services')
    expect(loc('list').locator('option')).to_have_count(4)
    loc('run').click()
    expect(loc('result')).to_have_text('Chat · reports OK')
    loc('list').select_option('1')
    expect(loc('run')).to_be_disabled()
    for query, result in [('fail','503'),('normal','transcript_semantic_unavailable')]:
        loc('query').fill(query)
        loc('search').click()
        expect(loc('result')).to_contain_text(result)
    mode('rooms')
    expect(loc('room').locator('option')).to_have_count(1)
    loc('history').click()
    expect(loc('result')).to_contain_text('<img')
    assert loc('result').locator('img').count() == 0
    loc('name').fill('Test')
    loc('message').fill('Example')
    page.once('dialog',lambda d:d.dismiss())
    loc('post').click()
    assert not posts
    page.once('dialog',lambda d:d.accept())
    loc('post').click()
    expect(loc('result')).to_contain_text('Logged in #sandbox')
    assert posts == [dict(name='Test',message='Example')]
    mode('file')
    loc('file').set_input_files(dict(name='sample.pdf',mimeType='application/pdf',buffer=b'file'))
    loc('analyze').click()
    expect(loc('result')).to_contain_text('Unsupported')
    loc('file').set_input_files(dict(name='sample.txt',mimeType='text/plain',buffer=b'Test text'))
    assert not attachments
    page.once('dialog',lambda d:d.accept())
    loc('analyze').click()
    expect(loc('result')).to_contain_text('Reviewed')
    assert attachments[-1]['page_context']['content']=='Test text' and not attachments[-1]['allow_actions']
    png = page.locator('#assistant-avatar').screenshot()
    loc('file').set_input_files(dict(name='example.png',mimeType='image/png',buffer=png))
    page.once('dialog',lambda d:d.accept())
    loc('analyze').click()
    expect(loc('result')).to_contain_text('Reviewed')
    assert attachments[-1]['images'][0]['data_url'].startswith('data:image/png;base64,')
    assert attachments[-1]['profile'] == 'vision_fast' and attachments[-1]['public_orb'] and attachments[-1]['attachment']
    mode('voice')
    expect(loc('voice').locator('option')).to_have_count(2)
    loc('voice').select_option('formant-us')
    loc('preview').click()
    expect(loc('result')).to_contain_text('Waiting for speech engine')
    loc('stop').click()
    expect(loc('result')).to_contain_text('Stopped waiting')
    loc('preview').click()
    expect(loc('download')).to_be_visible(timeout=7000)
    if width <= 640:
        expect(page.locator('#assistant-native-player')).to_be_visible()
        expect(page.locator('#assistant-open-mp3')).to_have_attribute('href',
            'https://sol.system42.one/v1/audio/jobs/'+job_id+'/audio')
        page.wait_for_function("""() => {
          const a = document.querySelector('#assistant-speech-audio');
          return a.controls && !a.muted && a.currentTime > 0 && a.src.endsWith('/audio');
        }""")
    else:
        page.wait_for_function("Array.from(document.querySelectorAll('audio')).some(a => a.src.startsWith('blob:') && a.currentTime > 0)")
    assert len(jobs)==1 and all(j['voice']=='formant-us' for j in jobs)
    assert 1 <= calls.count(('GET','/v1/audio/jobs/'+job_id)) <= 2
    mode('session')
    old = page.evaluate('localStorage.sol_session')
    page.once('dialog',lambda d:d.accept())
    loc('reset').click()
    expect(loc('result')).to_contain_text('New conversation')
    assert old != page.evaluate('localStorage.sol_session')
    assert page.locator('#assistant-bubble').evaluate('el=>el.scrollWidth <= el.clientWidth && el.getBoundingClientRect().top>=0')
    loc('tools-toggle').click()
    page.fill('#assistant-input','search knowledge for history')
    page.press('#assistant-input','Enter')
    expect(loc('result')).to_contain_text('Example result')
    assert not any(p=='/fake-write' for _,p in calls)
    # Opening an old conversation must not synthesize until the user presses Play.
    history = dict(messages=[dict(role='assistant',content='A restored answer.')])
    page.route('**/api/chat/history?*',lambda route:route.fulfill(
        content_type='application/json',body=json.dumps(history)))
    page.reload()
    expect(page.locator('#assistant-message')).to_have_text('A restored answer.')
    picker = page.locator('#assistant-voice-select')
    expect(picker).to_have_value('formant-us')
    expect(picker.locator('option')).to_have_count(2)
    assert len(jobs)==1
    play = page.locator('#assistant-play-pause')
    play.click()
    expect(play).to_have_text('Cancel')
    expect(play).to_have_text('Pause',timeout=7500)
    assert jobs[-1]['input']=='A restored answer.' and jobs[-1]['voice']=='formant-us'
    expect(play).to_have_text('Play')
    play.click()
    expect(play).to_have_text('Pause')
    assert len(jobs)==2
    if width <= 640:
        # A long neural reply should start before the second job completes.
        text = ' '.join(f'Sentence {n} is here to verify the entire passage.' for n in range(12))
        history['messages'][0]['content'] = text
        page.route('**/v1/audio/voices',lambda route:route.fulfill(content_type='application/json',
            body=json.dumps(dict(voices=[dict(id='narrator',engine='Chatterbox Nano',
                                             description='Narrator',access='public')]))))
        page.reload()
        expect(picker).to_have_value('narrator')
        expect(page.locator('#assistant-message')).to_have_text(text)
        play.click()
        expect(play).to_have_text('Pause')
        page.wait_for_timeout(200)
        assert len(jobs)==4 and len(jobs[-2]['input'])<=175
        assert ' '.join(j['input'] for j in jobs[-2:])==text
        assert all(j['voice']=='narrator' for j in jobs[-2:])
        page.wait_for_timeout(3200)
        expect(play).to_have_text('Pause')
        expect(play).to_have_text('Play')
        assert len(jobs)==4
    assert not errors,errors
    page.close()
    print('PASS',width,height,'WebMCP',native)


if __name__ == '__main__':
    with sync_playwright() as pw:
        browser=pw.chromium.launch()
        for config in [(393,696,False),(740,360,False),(1280,800,True)]:
            check(browser,*config)
        browser.close()
