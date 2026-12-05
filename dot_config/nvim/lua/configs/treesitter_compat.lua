-- Neovim 0.12 passes a list of nodes to treesitter directive handlers, but
-- nvim-treesitter's archived `master` branch (still pinned by NvChad v2.5)
-- expects a single TSNode. Unwrap the first node so markdown code-block
-- injections stop crashing with `attempt to call method 'range' (a nil value)`.
--
-- ponytail: this covers the get_node_text-based directives only, which is the
-- path that breaks markdown rendering. The full fix is dropping the archived
-- master branch once NvChad supports nvim-treesitter's `main` rewrite.
local get_node_text = vim.treesitter.get_node_text

vim.treesitter.get_node_text = function(node, source, opts)
  if type(node) == "table" and type(node[1]) == "userdata" then
    node = node[1]
  end

  return get_node_text(node, source, opts)
end
