// What of the screen is kept in the address: the view, the filters and the selection.
// Ids that no longer exist are dropped, so an old link still opens.

export function readView(query, model) {
  const departmentId = query.get('department');
  const selectedId = query.get('selected');
  return {
    isList: query.get('view') === 'list',
    departmentId: model.departments.has(departmentId) ? departmentId : null,
    hiddenTypes: new Set(query.getAll('hide').filter((id) => model.typesById.has(id))),
    selectedId: model.nodesById.has(selectedId) || model.edgesById.has(selectedId) ? selectedId : null,
  };
}

export function addressOf({ isList, departmentId, hiddenTypes, selectedId }) {
  const query = new URLSearchParams();
  if (isList) query.set('view', 'list');
  if (departmentId) query.set('department', departmentId);
  for (const id of hiddenTypes) query.append('hide', id);
  if (selectedId) query.set('selected', selectedId);
  return query.size ? `/graph?${query}` : '/graph';
}
