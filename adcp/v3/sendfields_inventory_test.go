package adcp

import (
	"go/ast"
	"go/parser"
	"go/token"
	"path/filepath"
	"reflect"
	"sort"
	"strconv"
	"strings"
	"testing"

	"github.com/stretchr/testify/assert"
	"github.com/stretchr/testify/require"
)

// sendFieldsInventory is every struct of this package that carries
// NullFields or ForceSendFields, with the fields each list accepts. A struct
// that gains a list, or loses one, is a decision: a []string makes a struct
// non-comparable, MarshalJSON is promoted by embedding, and the lists are part
// of the public API. The generator's output for the four
// request structs is pinned here too, so a change to its rule shows up.
var sendFieldsInventory = map[string]struct{ null, force []string }{
	"UpdateMediaBuyRequest":  {null: []string{"BudgetCapTimezone", "Bidding", "DailyBudgetCap", "FrequencyCap"}},
	"PackageUpdate":          {null: []string{"Bidding", "Budget", "DailyBudgetCap", "MinSpendTarget"}},
	"ControlMediaBuyRequest": {null: []string{"BudgetCapTimezone", "Bidding", "DailyBudgetCap", "FrequencyCap"}},
	"PackageControl":         {null: []string{"Bidding", "Budget", "DailyBudgetCap", "MinSpendTarget"}},
	"ProductsData":           {force: []string{"Sandbox"}},
	"Plan":                   {force: []string{"HumanReviewRequired"}},
}

type parsedPackage struct {
	structs   map[string]*ast.StructType
	methods   map[string]map[string]bool // type -> method -> pointer receiver
	embedders map[string][]string        // embedded type name -> "file: type"
}

func parsePackageSource(t *testing.T, includeTests bool) parsedPackage {
	t.Helper()
	files, err := filepath.Glob("*.go")
	require.NoError(t, err)
	out := parsedPackage{
		structs: map[string]*ast.StructType{}, methods: map[string]map[string]bool{},
		embedders: map[string][]string{},
	}
	fset := token.NewFileSet()
	for _, name := range files {
		if strings.HasSuffix(name, "_test.go") && !includeTests {
			continue
		}
		f, err := parser.ParseFile(fset, name, nil, 0)
		require.NoError(t, err, name)
		ast.Inspect(f, func(n ast.Node) bool {
			switch n := n.(type) {
			case *ast.TypeSpec:
				if st, ok := n.Type.(*ast.StructType); ok {
					if !strings.HasSuffix(name, "_test.go") {
						out.structs[n.Name.Name] = st
					}
				}
			case *ast.StructType:
				for _, field := range n.Fields.List {
					if len(field.Names) > 0 {
						continue
					}
					typ := field.Type
					if star, ok := typ.(*ast.StarExpr); ok {
						typ = star.X
					}
					if id, ok := typ.(*ast.Ident); ok {
						out.embedders[id.Name] = append(out.embedders[id.Name], name)
					}
				}
			case *ast.FuncDecl:
				if n.Recv == nil || len(n.Recv.List) != 1 || strings.HasSuffix(name, "_test.go") {
					return true
				}
				recv := n.Recv.List[0].Type
				ptr := false
				if star, ok := recv.(*ast.StarExpr); ok {
					recv, ptr = star.X, true
				}
				if id, ok := recv.(*ast.Ident); ok {
					if out.methods[id.Name] == nil {
						out.methods[id.Name] = map[string]bool{}
					}
					out.methods[id.Name][n.Name.Name] = ptr
				}
			}
			return true
		})
	}
	return out
}

func listTagNames(t *testing.T, st *ast.StructType, list string) (names []string, found bool) {
	t.Helper()
	for _, field := range st.Fields.List {
		if len(field.Names) != 1 || field.Names[0].Name != list {
			continue
		}
		require.NotNil(t, field.Tag, list)
		tag, err := strconv.Unquote(field.Tag.Value)
		require.NoError(t, err)
		st := reflect.StructTag(tag)
		assert.Equal(t, "-", st.Get("json"), "%s is not on the wire", list)
		names = strings.Split(st.Get("adcp"), ",")
		sort.Strings(names)
		return names, true
	}
	return nil, false
}

func TestSendFieldsInventory(t *testing.T) {
	src := parsePackageSource(t, false)
	for name, st := range src.structs {
		null, hasNull := listTagNames(t, st, "NullFields")
		force, hasForce := listTagNames(t, st, "ForceSendFields")
		want, listed := sendFieldsInventory[name]
		if !hasNull && !hasForce {
			assert.False(t, listed, "%s lost its list", name)
			continue
		}
		require.True(t, listed, "%s gained a list: add it to sendFieldsInventory, and check that it was comparable before (apidiff) and is not embedded", name)
		wantNull, wantForce := append([]string(nil), want.null...), append([]string(nil), want.force...)
		sort.Strings(wantNull)
		sort.Strings(wantForce)
		assert.Equal(t, hasNull, len(wantNull) > 0, name)
		assert.Equal(t, hasForce, len(wantForce) > 0, name)
		assert.Equal(t, wantNull, null, "%s.NullFields", name)
		assert.Equal(t, wantForce, force, "%s.ForceSendFields", name)

		// MarshalJSON has a value receiver, so it applies to a value that is
		// not addressable (a map element, a struct passed by value); the lists
		// are only read when it does.
		ptr, ok := src.methods[name]["MarshalJSON"]
		assert.True(t, ok && !ptr, "%s needs MarshalJSON with a value receiver", name)
		// The lists are for sending: no UnmarshalJSON of this package's own
		// fills them. Plan's reads the deprecated human_override and nothing else.
		_, hasUnmarshal := src.methods[name]["UnmarshalJSON"]
		assert.Equal(t, name == "Plan", hasUnmarshal, "%s: only Plan has an UnmarshalJSON, and it does not touch the lists", name)
	}
	for name := range sendFieldsInventory {
		_, ok := src.structs[name]
		assert.True(t, ok, "%s is gone", name)
	}
}

// A struct that embeds one of these types is encoded by the promoted
// MarshalJSON alone, which drops the outer struct's own fields on encode. Nothing in
// this package may do it (the tests included), and the docs tell callers not
// to.
func TestSendFieldsTypesAreNeverEmbedded(t *testing.T) {
	src := parsePackageSource(t, true)
	for name := range sendFieldsInventory {
		assert.Empty(t, src.embedders[name], "%s is embedded", name)
	}
}
