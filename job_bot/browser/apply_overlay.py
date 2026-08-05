"""In-browser overlay with copy-paste suggestions during manual external apply."""

import json
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from playwright.sync_api import Page

    from job_bot.filler.fill_suggestions import FillSuggestionSet


def inject_apply_overlay(page: "Page", suggestions: "FillSuggestionSet") -> None:
    """Inject a floating panel on the apply page with suggestions and a Done button."""
    payload = {
        "job_title": suggestions.job_title,
        "company": suggestions.company,
        "items": suggestions.to_dicts(),
    }
    page.evaluate(
        """(data) => {
            if (document.getElementById('job-bot-overlay')) return;
            window.__jobBotApplyDone = false;

            const style = document.createElement('style');
            style.textContent = `
                #job-bot-overlay {
                    position: fixed; top: 12px; right: 12px; z-index: 2147483647;
                    width: 360px; max-height: 90vh; overflow: auto;
                    background: #1a1a2e; color: #f5f5f5;
                    border-radius: 10px; box-shadow: 0 8px 32px rgba(0,0,0,0.35);
                    font-family: system-ui, -apple-system, sans-serif; font-size: 13px;
                }
                #job-bot-overlay .jb-header {
                    padding: 12px 14px; background: #16213e;
                    border-radius: 10px 10px 0 0; position: sticky; top: 0;
                }
                #job-bot-overlay .jb-header h3 { margin: 0 0 4px; font-size: 14px; }
                #job-bot-overlay .jb-header p { margin: 0; color: #aaa; font-size: 12px; }
                #job-bot-overlay .jb-body { padding: 10px 12px 12px; }
                #job-bot-overlay .jb-item {
                    background: #0f3460; border-radius: 6px; padding: 8px 10px;
                    margin-bottom: 8px;
                }
                #job-bot-overlay .jb-row {
                    display: flex; justify-content: space-between; align-items: flex-start; gap: 6px;
                }
                #job-bot-overlay .jb-label { font-weight: 600; font-size: 12px; }
                #job-bot-overlay .jb-hint { color: #9ab; font-size: 11px; margin-top: 3px; }
                #job-bot-overlay .jb-value {
                    margin-top: 5px; font-family: ui-monospace, monospace; font-size: 11px;
                    white-space: pre-wrap; word-break: break-word; color: #e8e8e8;
                    max-height: 120px; overflow: auto;
                }
                #job-bot-overlay .jb-copy {
                    background: #e94560; color: #fff; border: none; border-radius: 4px;
                    padding: 3px 8px; font-size: 11px; cursor: pointer; flex-shrink: 0;
                }
                #job-bot-overlay .jb-copy.ok { background: #0a7; }
                #job-bot-overlay .jb-done {
                    width: 100%; margin-top: 4px; padding: 10px;
                    background: #f60; color: #fff; border: none; border-radius: 6px;
                    font-size: 14px; font-weight: 600; cursor: pointer;
                }
                #job-bot-overlay .jb-done:hover { background: #e55a00; }
                #job-bot-overlay .jb-minimize {
                    float: right; background: transparent; border: none; color: #aaa;
                    cursor: pointer; font-size: 18px; line-height: 1;
                }
            `;
            document.head.appendChild(style);

            const root = document.createElement('div');
            root.id = 'job-bot-overlay';
            root.innerHTML = `
                <div class="jb-header">
                    <button class="jb-minimize" title="Minimize">−</button>
                    <h3>Job Bot — Fill suggestions</h3>
                    <p>${data.job_title} @ ${data.company}</p>
                </div>
                <div class="jb-body">
                    <div id="job-bot-items"></div>
                    <button class="jb-done" id="job-bot-done">Done applying — close when finished</button>
                </div>
            `;
            document.body.appendChild(root);

            const itemsEl = root.querySelector('#job-bot-items');
            data.items.forEach((item) => {
                const block = document.createElement('div');
                block.className = 'jb-item';
                const hint = item.look_for
                    ? `<div class="jb-hint">Look for: ${item.look_for}</div>` : '';
                block.innerHTML = `
                    <div class="jb-row">
                        <span class="jb-label">${item.label}</span>
                        <button class="jb-copy" type="button">Copy</button>
                    </div>
                    ${hint}
                    <div class="jb-value"></div>
                `;
                block.querySelector('.jb-value').textContent = item.value;
                block.querySelector('.jb-copy').onclick = (e) => {
                    navigator.clipboard.writeText(item.value).then(() => {
                        e.target.textContent = 'Copied!';
                        e.target.classList.add('ok');
                        setTimeout(() => {
                            e.target.textContent = 'Copy';
                            e.target.classList.remove('ok');
                        }, 1200);
                    });
                };
                itemsEl.appendChild(block);
            });

            root.querySelector('#job-bot-done').onclick = () => {
                window.__jobBotApplyDone = true;
                root.querySelector('#job-bot-done').textContent = 'Closing…';
            };

            let minimized = false;
            root.querySelector('.jb-minimize').onclick = () => {
                minimized = !minimized;
                root.querySelector('.jb-body').style.display = minimized ? 'none' : 'block';
                root.querySelector('.jb-minimize').textContent = minimized ? '+' : '−';
            };
        }""",
        payload,
    )


def is_apply_done(page: "Page") -> bool:
    try:
        return bool(page.evaluate("() => window.__jobBotApplyDone === true"))
    except Exception:
        return False


def overlay_present(page: "Page") -> bool:
    try:
        return bool(page.evaluate("() => !!document.getElementById('job-bot-overlay')"))
    except Exception:
        return False
