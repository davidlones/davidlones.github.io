"""Run with Python Playwright and Chromium. All network requests are intercepted."""
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright, expect

SITE = Path(__file__).resolve().parents[1] / 'site'
ARTICLE = 'the-feed-is-watching.html'


def check(browser, width, height):
    page = browser.new_page(viewport=dict(width=width, height=height), has_touch=width < 640)
    page.set_default_timeout(3500)
    errors, questions = [], []
    page.on('pageerror', lambda error: errors.append(str(error)))

    def respond(route):
        path = urlsplit(route.request.url).path
        if path in ('/', '/gui'):
            return route.fulfill(path=str(SITE / 'index.html'), content_type='text/html')
        if path in ('/assets/hue-visualizer.js', '/assets/sol-resident.js'):
            return route.fulfill(path=str(SITE / path[1:]))
        if path == '/' + ARTICLE:
            return route.fulfill(content_type='text/html', body=(
                '<title>Test article</title><article><h1>Test article</h1>'
                '<p>Correlation and prediction are different.</p></article>'))
        if path == '/api/chat':
            questions.append(route.request.post_data_json)
            return route.fulfill(content_type='application/json', body='{"message":"Test answer","grounded":true}')
        if path.startswith('/api/'):
            return route.fulfill(content_type='application/json', body='{"messages":[]}')
        route.abort()

    page.route('**/*', respond)
    page.goto('https://sol.system42.one/gui?assistant=open&i=' + ARTICLE)
    page.add_style_tag(content='#assistant-avatar { animation: none }')
    find = page.locator
    expect(find('#assistant-status')).to_have_text('Page context ready')
    expect(find('#assistant-userline')).to_contain_text('Test article')
    expect(find('#assistant-read-page')).to_be_enabled()
    bubble = find('#assistant-bubble')
    assert bubble.evaluate('el => el.scrollWidth <= el.clientWidth && el.getBoundingClientRect().top >= 0')
    assert find('.assistant-transcript').bounding_box()['height'] >= 90
    find('#assistant-help-button').click()
    expect(find('#assistant-panel-dialog')).to_be_visible()
    find('#assistant-panel-dialog-close').click()
    expect(find('#assistant-status')).to_have_text('Page context ready')
    find('#assistant-input').fill('Keep this draft')
    find('#assistant-suggestions button').first.click()
    expect(find('#assistant-message')).to_have_text('Test answer')
    assert any('Correlation' in q.get('page_context', {}).get('content', '') for q in questions)
    expect(find('#assistant-input')).to_have_value('Keep this draft')
    find('#assistant-collapse').click()
    assert bubble.evaluate('el => el.inert')
    find('#assistant-avatar').click()
    assert not bubble.evaluate('el => el.inert')
    find('.win95-window:visible [data-action=close]').first.evaluate('el => el.click()')
    expect(find('#assistant-input')).to_have_attribute('placeholder', 'Ask Sol…')
    expect(find('#assistant-read-page')).to_be_disabled()
    expect(find('#assistant-message')).to_have_text('Test answer')
    assert not errors, errors
    page.close()
    print('PASS', width, height)


if __name__ == '__main__':
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        for size in [(393, 696), (320, 480), (1280, 800)]:
            check(browser, *size)
        browser.close()
