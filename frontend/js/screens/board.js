// The tasks of one GitHub project in columns by status.

import { api } from '../lib/api.js';
import { h } from '../lib/dom.js';
import { tr } from '../lib/i18n.js';
import { navigate } from '../lib/router.js';
import { menuButton } from '../ui/menu.js';
import { emptyState } from '../ui/states.js';
import { viewSwitch } from './backlog/task-list.js';
import { createBoard } from './board/view.js';

const LAST_PROJECT = 'orbit_board_project';

const addressOf = (project) => `/backlog/board/${project.id}`;

// A browser may refuse storage; the board then opens with the first project.
function lastProject(projects) {
  try {
    const id = localStorage.getItem(LAST_PROJECT);
    return projects.find((project) => project.id === id) ?? projects[0];
  } catch {
    return projects[0];
  }
}

function rememberProject({ id }) {
  try {
    localStorage.setItem(LAST_PROJECT, id);
  } catch { /* see above */ }
}

const noProjects = () => ({
  title: tr('board.title'),
  actions: viewSwitch('board'),
  content: emptyState(tr('board.no_projects_title'), tr('board.no_projects_text')),
});

// Two organizations may both have a "Roadmap".
const fullName = (project, organizations) =>
  `${organizations.find(({ id }) => id === project.organization_id).login} / ${project.title}`;

const projectChoice = (current, { projects, organizations }) => menuButton({
  label: tr('board.change_project'),
  text: [tr('board.change_project'), h('span', { 'aria-hidden': 'true' }, '\u25be')],
  items: () => projects.map((project) => ({
    text: fullName(project, organizations),
    isCurrent: project.id === current.id,
    onSelect: () => navigate(addressOf(project)),
  })),
});

export async function screen({ params, signal }) {
  const filtersRequest = api.get('/backlog/filters', { signal });
  if (!params.projectId) {
    const { projects } = await filtersRequest;
    if (!projects.length) return noProjects();
    await navigate(addressOf(lastProject(projects)), { replace: true });
    return {};
  }

  const [filters, board] = await Promise.all([
    filtersRequest, api.get(`/projects/${params.projectId}/board`, { signal }),
  ]);
  rememberProject(board.project);
  return {
    title: () => board.project.title,
    actions: [filters.projects.length > 1 && projectChoice(board.project, filters), viewSwitch('board')],
    content: createBoard(board, signal),
  };
}
