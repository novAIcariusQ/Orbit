// The graph as the screen reads it: who is inside whom, who is related to whom, what a
// filter leaves visible. No page and no requests here.

export const nameOf = (node) => (node.department ?? node.person).name;

const byName = (one, other) => nameOf(one).localeCompare(nameOf(other));

export function createModel({ nodes, edges, relation_types: types }) {
  const nodesById = new Map(nodes.map((node) => [node.id, node]));
  const typesById = new Map(types.map((type) => [type.id, type]));
  const edgesById = new Map(edges.map((edge) => [edge.id, edge]));
  const departments = new Map(nodes.filter((node) => node.department).map((node) => [node.department.id, node]));
  const people = new Map(nodes.filter((node) => node.person).map((node) => [node.person.id, node]));

  const parentOf = (node) => departments.get(node.department?.parent_id) ?? null;

  const childrenOf = (parent) =>
    [...departments.values()].filter((node) => parentOf(node) === parent).sort(byName);

  const treeOf = (parent, depth = 0) =>
    childrenOf(parent).flatMap((node) => [{ node, depth }, ...treeOf(node, depth + 1)]);

  const relationsOf = (node) =>
    edges.filter((edge) => edge.from_node_id === node.id || edge.to_node_id === node.id);

  const ledBy = (node) =>
    [...departments.values()].filter(({ department }) => node.person && department.head?.id === node.person.id);

  // A person belongs to a department by the People card, as its head, or by a relation
  // drawn to it: any one of them may be missing while the graph is being built.
  function inside(departmentId) {
    const root = departments.get(departmentId);
    const found = new Set([root, ...treeOf(root).map(({ node }) => node)]);
    const ids = new Set([...found].map((node) => node.department.id));
    for (const node of people.values()) {
      const isMember = node.department_ids.some((id) => ids.has(id));
      const isHead = ledBy(node).some((department) => ids.has(department.department.id));
      const isLinked = relationsOf(node).some((edge) =>
        ids.has(nodesById.get(edge.from_node_id).department?.id) || ids.has(nodesById.get(edge.to_node_id).department?.id));
      if (isMember || isHead || isLinked) found.add(node);
    }
    return [...found];
  }

  function visible({ departmentId, hiddenTypes }) {
    const shown = departmentId ? inside(departmentId) : nodes;
    const nodeIds = new Set(shown.map((node) => node.id));
    const shownEdges = edges.filter((edge) =>
      nodeIds.has(edge.from_node_id) && nodeIds.has(edge.to_node_id) && !hiddenTypes.has(edge.type_id));
    return { nodeIds, edgeIds: new Set(shownEdges.map((edge) => edge.id)) };
  }

  return {
    nodes, edges, types, nodesById, edgesById, typesById, departments, people,
    parentOf, childrenOf, treeOf, relationsOf, ledBy, visible,
  };
}
