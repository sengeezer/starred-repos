const compare = new Intl.Collator(undefined, { sensitivity: 'base', numeric: true }).compare;
const sorts = {
  recent: (a, b) => Date.parse(b.starred_at) - Date.parse(a.starred_at),
  name: (a, b) => compare(a.full_name, b.full_name),
  stars: (a, b) => b.stargazers_count - a.stargazers_count,
};

export function filterRepositories(repositories, { query = '', types = [], subjects = [], sort = 'recent' } = {}) {
  const terms = query.toLowerCase().trim().split(/\s+/).filter(Boolean);
  return repositories.filter(repo => {
    if (types.length && !types.some(type => repo.types.includes(type))) return false;
    if (subjects.length && !subjects.some(subject => repo.subjects.includes(subject))) return false;
    if (!terms.length) return true;
    const searchable = [
      repo.full_name, repo.description, repo.language, ...repo.topics, ...repo.types, ...repo.subjects,
    ].join(' ').toLowerCase();
    return terms.every(term => searchable.includes(term));
  }).sort(Object.hasOwn(sorts, sort) ? sorts[sort] : sorts.recent);
}

const stars = new Intl.NumberFormat();
const stamp = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' });

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function card(repo) {
  const article = element('article');
  const heading = element('h2');
  if (/^[a-z\d-]+\/[a-z\d_.-]+$/i.test(repo.full_name) &&
      !['.', '..'].includes(repo.full_name.split('/')[1]) &&
      repo.html_url === `https://github.com/${repo.full_name}`) {
    const link = element('a', repo.full_name);
    link.href = repo.html_url;
    heading.append(link);
  } else {
    heading.textContent = repo.full_name;
  }
  const labels = element('div', undefined, 'labels');
  for (const type of repo.types) labels.append(element('span', type, 'label'));
  for (const subject of repo.subjects) labels.append(element('span', subject, 'label subject'));
  const details = element('div', undefined, 'details');
  if (repo.language) details.append(element('span', repo.language));
  details.append(element('span', `${stars.format(repo.stargazers_count)} stars`));
  article.append(heading, element('p', repo.description || 'No description provided.'), labels, details);
  return article;
}

async function start() {
  const get = id => document.getElementById(id);
  try {
    const response = await fetch('./catalog.json', { cache: 'no-cache' });
    if (!response.ok) throw new Error(`Catalog request returned HTTP ${response.status}`);
    const { repositories, taxonomy, updated_at: updatedAt } = await response.json();
    if (!Array.isArray(repositories) || !Array.isArray(taxonomy?.types) || !Array.isArray(taxonomy?.subjects)) {
      throw new Error('Invalid catalog response');
    }

    const query = get('query');
    const sort = get('sort');
    const facets = { types: new Map(), subjects: new Map() };
    const facetNames = { types: 'Type', subjects: 'Subject' };

    function render() {
      const options = { query: query.value, sort: sort.value, types: [], subjects: [] };
      const chips = document.createDocumentFragment();
      for (const [facet, checkboxes] of Object.entries(facets)) {
        for (const [value, checkbox] of checkboxes) {
          if (!checkbox.checked) continue;
          options[facet].push(value);
          const chip = element('button', `${facetNames[facet]}: ${value} ×`);
          chip.type = 'button';
          chip.setAttribute('aria-label', `Remove ${facetNames[facet]}: ${value}`);
          chip.addEventListener('click', () => {
            checkbox.checked = false;
            render();
            checkbox.focus();
          });
          chips.append(chip);
        }
      }
      const active = chips.childElementCount > 0 || query.value.trim() !== '';
      get('chips').replaceChildren(chips);
      get('active').hidden = !active;
      const filtered = filterRepositories(repositories, options);
      get('result-count').textContent = `Showing ${filtered.length} of ${repositories.length} repositories`;
      get('no-results').hidden = filtered.length > 0 || !active;
      get('empty-catalog').hidden = repositories.length > 0 || active;
      get('results').replaceChildren(...filtered.map(card));
    }

    function clear() {
      query.value = '';
      for (const checkboxes of Object.values(facets)) {
        for (const checkbox of checkboxes.values()) checkbox.checked = false;
      }
      render();
      query.focus();
    }

    for (const [facet, checkboxes] of Object.entries(facets)) {
      for (const value of taxonomy[facet]) {
        const label = element('label');
        const checkbox = element('input');
        checkbox.type = 'checkbox';
        checkbox.addEventListener('change', render);
        checkboxes.set(value, checkbox);
        label.append(checkbox, document.createTextNode(value));
        get(facet).append(label);
      }
    }
    query.addEventListener('input', render);
    sort.addEventListener('change', render);
    get('clear').addEventListener('click', clear);
    get('reset').addEventListener('click', clear);
    const time = get('updated-at');
    time.dateTime = updatedAt;
    time.textContent = stamp.format(new Date(updatedAt));
    render();
    get('refresh').hidden = false;
    get('controls').hidden = false;
  } catch (error) {
    console.error('Catalog load failed:', error);
    get('error').hidden = false;
  } finally {
    get('loading').hidden = true;
  }
}

if (typeof document !== 'undefined') void start();
