import assert from 'node:assert/strict';
import test from 'node:test';

import { filterRepositories } from '../../site/app.js';

const repos = [
  { full_name: 'orbit/Zebra', description: 'Fast shell utilities', topics: ['terminal'],
    language: 'Rust', types: ['tool'], subjects: ['programming'], starred_at: '2026-01-04T00:00:00Z', stargazers_count: 20 },
  { full_name: 'atlas/Atlas', description: 'Fast reference', topics: ['design-systems'],
    language: null, types: ['book'], subjects: ['design', 'web'], starred_at: '2026-01-04T00:00:00Z', stargazers_count: 40 },
  { full_name: 'orbit/Builder', description: 'Fast page tooling', topics: ['frontend'],
    language: 'JavaScript', types: ['library', 'tool'], subjects: ['web'], starred_at: '2026-01-01T00:00:00Z', stargazers_count: 40 },
];
const names = options => filterRepositories(repos, options).map(repo => repo.full_name);

test('search matches each public metadata field and facet label', () => {
  for (const query of ['  ORBIT zebra ', 'shell utilities', 'terminal', 'RUST', 'programming']) {
    assert.deepEqual(names({ query }), ['orbit/Zebra']);
  }
  assert.deepEqual(names({ query: 'library' }), ['orbit/Builder']);
  assert.deepEqual(names({ query: 'rust book' }), []);
});

test('values within a facet are OR; search and facets are AND', () => {
  assert.deepEqual(names({ types: ['book', 'library'] }), ['atlas/Atlas', 'orbit/Builder']);
  assert.deepEqual(names({ subjects: ['design', 'programming'] }), ['orbit/Zebra', 'atlas/Atlas']);
  assert.deepEqual(names({
    query: 'FAST orbit', types: ['book', 'tool'], subjects: ['design', 'web'],
  }), ['orbit/Builder']);
  assert.deepEqual(names({ query: 'nothing matches' }), []);
});

test('sort modes keep ties stable without mutating the catalog', () => {
  assert.deepEqual(names({ sort: 'recent' }), ['orbit/Zebra', 'atlas/Atlas', 'orbit/Builder']);
  assert.deepEqual(names({ sort: 'name' }), ['atlas/Atlas', 'orbit/Builder', 'orbit/Zebra']);
  assert.deepEqual(names({ sort: 'stars' }), ['atlas/Atlas', 'orbit/Builder', 'orbit/Zebra']);
  assert.equal(repos[0].full_name, 'orbit/Zebra');
});
