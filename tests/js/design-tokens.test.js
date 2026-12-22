import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

const tokensCss = readFileSync(new URL('../../resources/css/tokens/direction-041.css', import.meta.url), 'utf8');
const layerCss = readFileSync(new URL('../../resources/css/m16-dashboard-041.css', import.meta.url), 'utf8');

const defined = new Set([...tokensCss.matchAll(/^\s*(--m16-[a-z0-9-]+):/gm)].map((match) => match[1]));

test('the token file declares values only, on :root', () => {
    const withoutComments = tokensCss.replace(/\/\*[\s\S]*?\*\//g, '');
    const selectors = [...withoutComments.matchAll(/([^{}]+)\{/g)].map((match) => match[1].trim());
    assert.deepEqual(selectors, [':root']);
    assert.ok(defined.size >= 30);
});

test('every --m16 token used by the Customer Dashboard stylesheet is defined', () => {
    const used = new Set([...layerCss.matchAll(/var\((--m16-[a-z0-9-]+)/g)].map((match) => match[1]));
    assert.ok(used.size > 0);
    for (const name of used) assert.ok(defined.has(name), `${name} is used but not defined`);
});

test('stylesheet imports the token file before any rule', () => {
    const firstStatement = layerCss.replace(/\/\*[\s\S]*?\*\//g, '').trim().split('\n')[0];
    assert.equal(firstStatement, "@import './tokens/direction-041.css';");
});

test('the Customer Dashboard layer uses tokens only and is loaded by console.css, not by the public pages', () => {
    const read = (name) => readFileSync(new URL(`../../resources/css/${name}`, import.meta.url), 'utf8');

    assert.deepEqual(layerCss.match(/#[0-9a-fA-F]{3,8}/g) ?? [], [], 'No raw hex values.');
    assert.match(read('console.css'), /@import '\.\/m16-dashboard-041\.css';/);
    for (const name of ['marketing.css', 'home.css']) assert.doesNotMatch(read(name), /m16-dashboard-041/);
    const rulesOnly = layerCss.replace(/\/\*[\s\S]*?\*\//g, '');
    assert.doesNotMatch(rulesOnly, /^\s*(body|html|\*)[\s,{]/m, 'Rules stay scoped to the website list.');
});

test('all homepage motion is inside a no-preference reduced-motion query', () => {
    const homeCss = readFileSync(new URL('../../resources/css/home.css', import.meta.url), 'utf8').replace(/\/\*[\s\S]*?\*\//g, '');
    const start = homeCss.indexOf('@media (prefers-reduced-motion: no-preference)');
    assert.ok(start > 0);
    assert.doesNotMatch(homeCss.slice(0, start), /\banimation(-name)?:|scroll-behavior:\s*smooth/);
});
