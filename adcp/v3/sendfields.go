package adcp

import (
	"bytes"
	"encoding/json"
	"errors"
	"fmt"
	"reflect"
	"strings"
	"sync"
)

// NullFields and ForceSendFields
//
// A request field has more states on the wire than a Go field holds. Some
// schemas give JSON null a meaning of its own ("null removes the cap"), and
// some give an explicit false or 0 a meaning that omission does not have. A
// struct field tagged omitempty cannot send either.
//
// A struct that needs them carries two lists, named as in Google's API client
// for Go (google.golang.org/api, internal/gensupport/json.go):
//
//	NullFields      []string `json:"-" adcp:"DailyBudgetCap,BudgetCapTimezone"`
//	ForceSendFields []string `json:"-" adcp:"Sandbox"`
//
// An entry is the Go name of a field. NullFields sends the listed fields as
// null. ForceSendFields sends the listed fields even when they hold their zero
// value. The `adcp` tag on each list names the fields it accepts: the ones
// whose schema accepts null, and the optional bools and numbers whose zero
// value is a value of its own. Any other name is an error. A struct without a
// list is not covered here. The lists are additive: a struct that carries them
// still has the field types it had, and a value with both lists empty encodes
// to the same bytes as before. What differs is listed at the end of this
// comment: an encoding error comes back wrapped in a *json.MarshalerError, and
// embedding behaves differently.
//
// The lists are for sending. Decoding does not fill them, and nothing here
// changes how any type decodes: an explicit null is still read as not sent, as
// it always was. A receiver that must tell "null" from "absent" reads the raw
// JSON (a json.RawMessage, or a map[string]json.RawMessage of the object).
//
// Where this differs from Google's client:
//   - An entry that is not a field of the struct, or is a field the list does
//     not accept, is an error when the struct is encoded. Google ignores an
//     unknown name, so a typo there silently loses a clear. The error matches
//     ErrInvalidSendField with errors.Is.
//   - A field in NullFields with a non-empty value is an error, as in Google's
//     client; a name in both lists is sent as null when the field is empty. A
//     field that holds ClearField() (a typed nil pointer in an `any`) already
//     encodes as null, so it counts as empty there.
//   - Google's NullFields also takes "Field.key" to null one map entry. Here
//     that is an unknown name.
//   - The struct's keys keep field order. Google builds a map, so its keys come
//     out sorted.
//
// A struct that embeds one of these types promotes its MarshalJSON, so it
// encodes only the embedded fields and drops its own: use a named field, not
// embedding. Embedding a nil pointer to one of them panics in json.Marshal,
// where the nil pointer used to be omitted. A Go value that contains itself
// through one of these types overflows the stack instead of returning
// encoding/json's cycle error.

// ErrInvalidSendField is wrapped by the error returned when a NullFields or
// ForceSendFields entry cannot be sent: the name is not a field of the struct,
// the list does not accept the field, or a NullFields entry has a value.
var ErrInvalidSendField = errors.New("adcp: invalid NullFields or ForceSendFields entry")

// sendTag is the struct tag on a list field that names the fields it accepts.
const sendTag = "adcp"

// sendField is a field that encoding/json encodes under the struct's tags.
type sendField struct {
	goName   string
	jsonName string
	omit     bool // tagged omitempty or omitzero: absent from the output when empty
	index    int
	typ      reflect.Type
}

// sendMeta describes the lists of one struct type. It is built once.
type sendMeta struct {
	err      error
	name     string // the type's public name, for errors
	fields   []sendField
	byGo     map[string]int // Go name -> index in fields
	forceIdx int            // index of the ForceSendFields struct field, or -1
	nullIdx  int            // index of the NullFields struct field, or -1
	forceOK  map[string]bool
	nullOK   map[string]bool
}

var sendMetas sync.Map // reflect.Type -> *sendMeta

// sendMetaFor returns the lists of t, a struct converted from the public type
// T: its name is the one errors report.
func sendMetaFor[T any](t reflect.Type) *sendMeta {
	if m, ok := sendMetas.Load(t); ok {
		return m.(*sendMeta)
	}
	m, _ := sendMetas.LoadOrStore(t, buildSendMeta(reflect.TypeFor[T]().Name(), t))
	return m.(*sendMeta)
}

func buildSendMeta(name string, t reflect.Type) *sendMeta {
	m := &sendMeta{
		name: name, byGo: map[string]int{}, forceIdx: -1, nullIdx: -1,
		forceOK: map[string]bool{}, nullOK: map[string]bool{},
	}
	fail := func(format string, args ...any) *sendMeta {
		m.err = fmt.Errorf("adcp: %s: "+format, append([]any{name}, args...)...)
		return m
	}
	if t.Kind() != reflect.Struct {
		return fail("not a struct")
	}
	for i := range t.NumField() {
		f := t.Field(i)
		if f.Anonymous {
			return fail("embedded field %s: embedding promotes MarshalJSON; use a named field", f.Name)
		}
		if !f.IsExported() {
			continue
		}
		tag := f.Tag.Get("json")
		switch {
		case f.Name == "ForceSendFields" && tag == "-":
			if f.Type != reflect.TypeFor[[]string]() {
				return fail("ForceSendFields must be []string")
			}
			m.forceIdx = i
			continue
		case f.Name == "NullFields" && tag == "-":
			if f.Type != reflect.TypeFor[[]string]() {
				return fail("NullFields must be []string")
			}
			m.nullIdx = i
			continue
		case tag == "-":
			continue
		}
		jsonName, opts, _ := strings.Cut(tag, ",")
		if jsonName == "" {
			jsonName = f.Name
		}
		sf := sendField{goName: f.Name, jsonName: jsonName, index: i, typ: f.Type}
		for _, o := range strings.Split(opts, ",") {
			if o == "omitempty" || o == "omitzero" {
				sf.omit = true
			}
		}
		m.byGo[f.Name] = len(m.fields)
		m.fields = append(m.fields, sf)
	}
	for _, spec := range []struct {
		idx int
		ok  map[string]bool
		why string
	}{
		{m.forceIdx, m.forceOK, "ForceSendFields"},
		{m.nullIdx, m.nullOK, "NullFields"},
	} {
		if spec.idx < 0 {
			continue
		}
		for _, n := range strings.Split(t.Field(spec.idx).Tag.Get(sendTag), ",") {
			if n == "" {
				continue
			}
			fi, ok := m.byGo[n]
			if !ok {
				return fail("%s accepts %q, which is not a field", spec.why, n)
			}
			if spec.why == "ForceSendFields" && !scalarKind(m.fields[fi].typ.Kind()) {
				return fail("ForceSendFields accepts %q, which is not a bool, number or string", n)
			}
			spec.ok[n] = true
		}
	}
	return m
}

func scalarKind(k reflect.Kind) bool {
	switch k {
	case reflect.Bool, reflect.String,
		reflect.Int, reflect.Int8, reflect.Int16, reflect.Int32, reflect.Int64,
		reflect.Uint, reflect.Uint8, reflect.Uint16, reflect.Uint32, reflect.Uint64,
		reflect.Float32, reflect.Float64:
		return true
	}
	return false
}

// isEmptyValue reports whether v is the empty value of its type, as
// encoding/json's omitempty does and as Google's client does for a field in
// NullFields.
func isEmptyValue(v reflect.Value) bool {
	switch v.Kind() {
	case reflect.Array, reflect.Map, reflect.Slice, reflect.String:
		return v.Len() == 0
	case reflect.Bool:
		return !v.Bool()
	case reflect.Int, reflect.Int8, reflect.Int16, reflect.Int32, reflect.Int64:
		return v.Int() == 0
	case reflect.Uint, reflect.Uint8, reflect.Uint16, reflect.Uint32, reflect.Uint64, reflect.Uintptr:
		return v.Uint() == 0
	case reflect.Float32, reflect.Float64:
		return v.Float() == 0
	case reflect.Interface, reflect.Pointer:
		return v.IsNil()
	}
	return false
}

// holdsTypedNil reports whether v is an interface that holds a nil pointer,
// map or slice. ClearField returns the first; all three encode as null already,
// so a field that holds one and is also in NullFields is sent as null, not
// refused.
func holdsTypedNil(v reflect.Value) bool {
	if v.Kind() != reflect.Interface || v.IsNil() {
		return false
	}
	switch e := v.Elem(); e.Kind() {
	case reflect.Pointer, reflect.Map, reflect.Slice:
		return e.IsNil()
	}
	return false
}

// encodeWire encodes v as encoding/json would, without escaping HTML: the
// encoder that carries the result applies its own setting to it.
func encodeWire(v any) ([]byte, error) {
	var buf bytes.Buffer
	enc := json.NewEncoder(&buf)
	enc.SetEscapeHTML(false)
	if err := enc.Encode(v); err != nil {
		return nil, err
	}
	return bytes.TrimSuffix(buf.Bytes(), []byte("\n")), nil
}

// marshalSendFields is the MarshalJSON of the struct T that carries the lists.
// v is a T converted to a type without methods. With both lists empty the
// result is what encoding/json gives for v.
func marshalSendFields[T any](v any) ([]byte, error) {
	base, err := encodeWire(v)
	if err != nil {
		return nil, err
	}
	return applySendFields[T](base, v)
}

// applySendFields adds the members the lists ask for to base, the encoding of
// v, a T converted to a type without methods.
func applySendFields[T any](base []byte, v any) ([]byte, error) {
	rv := reflect.ValueOf(v)
	m := sendMetaFor[T](rv.Type())
	if m.err != nil {
		return nil, m.err
	}
	var force, null []string
	if m.forceIdx >= 0 {
		force = rv.Field(m.forceIdx).Interface().([]string)
	}
	if m.nullIdx >= 0 {
		null = rv.Field(m.nullIdx).Interface().([]string)
	}
	if len(force) == 0 && len(null) == 0 {
		return base, nil
	}

	type change struct {
		field sendField
		raw   []byte // the encoded value
	}
	var changes []change
	seen := map[string]bool{}
	for _, n := range null {
		if seen[n] {
			continue
		}
		seen[n] = true
		fi, ok := m.byGo[n]
		if !ok {
			return nil, fmt.Errorf("%w: NullFields: %q is not a field of %s", ErrInvalidSendField, n, m.name)
		}
		if !m.nullOK[n] {
			return nil, fmt.Errorf("%w: NullFields: %s.%s does not accept null", ErrInvalidSendField, m.name, n)
		}
		f := m.fields[fi]
		if !isEmptyValue(rv.Field(f.index)) && !holdsTypedNil(rv.Field(f.index)) {
			return nil, fmt.Errorf("%w: NullFields: %s.%s has a value", ErrInvalidSendField, m.name, n)
		}
		changes = append(changes, change{f, []byte("null")})
	}
	for _, n := range force {
		if seen[n] {
			continue // in NullFields too: null wins, as in Google's client
		}
		seen[n] = true
		fi, ok := m.byGo[n]
		if !ok {
			return nil, fmt.Errorf("%w: ForceSendFields: %q is not a field of %s", ErrInvalidSendField, n, m.name)
		}
		if !m.forceOK[n] {
			return nil, fmt.Errorf("%w: ForceSendFields: %s.%s cannot be force-sent", ErrInvalidSendField, m.name, n)
		}
		f := m.fields[fi]
		fv := rv.Field(f.index)
		if !f.omit || !isEmptyValue(fv) {
			continue // already in the output
		}
		raw, err := json.Marshal(fv.Interface())
		if err != nil {
			return nil, err
		}
		changes = append(changes, change{f, raw})
	}

	members, ok := splitMembers(base)
	if !ok {
		return nil, fmt.Errorf("adcp: %s: encoded value is not a JSON object", m.name)
	}
	fieldOrder := map[string]int{}
	for _, f := range m.fields {
		fieldOrder[f.jsonName] = f.index
	}
	for _, c := range changes {
		key, err := json.Marshal(c.field.jsonName)
		if err != nil {
			return nil, err
		}
		member := sendMember{key: c.field.jsonName, text: append(append(key, ':'), c.raw...)}
		if i := indexMember(members, c.field.jsonName); i >= 0 {
			if string(c.raw) == "null" {
				members[i] = member
			}
			continue
		}
		at := len(members)
		for i, e := range members {
			if o, known := fieldOrder[e.key]; known && o > c.field.index {
				at = i
				break
			}
		}
		members = append(members, sendMember{})
		copy(members[at+1:], members[at:])
		members[at] = member
	}

	var out bytes.Buffer
	out.WriteByte('{')
	for i, e := range members {
		if i > 0 {
			out.WriteByte(',')
		}
		out.Write(e.text)
	}
	out.WriteByte('}')
	return out.Bytes(), nil
}

type sendMember struct {
	key  string
	text []byte // `"key":value`
}

func indexMember(members []sendMember, key string) int {
	for i, e := range members {
		if e.key == key {
			return i
		}
	}
	return -1
}

// splitMembers splits the JSON object in b, which is valid, into its members.
func splitMembers(b []byte) ([]sendMember, bool) {
	var members []sendMember
	ok := scanObject(b, func(key []byte, start, end int) {
		members = append(members, sendMember{key: keyString(key), text: b[start:end]})
	})
	return members, ok
}

// keyString is the text of an object key as scanObject returns it, which is
// still escaped.
func keyString(key []byte) string {
	if bytes.IndexByte(key, '\\') < 0 {
		return string(key)
	}
	var k string
	if err := json.Unmarshal(append(append([]byte{'"'}, key...), '"'), &k); err != nil {
		return string(key)
	}
	return k
}

// scanObject calls fn for each member of the JSON object in b: the key without
// its quotes (as written, so still escaped) and the member's extent in b. b
// must be valid JSON; it reports false when it is not an object.
func scanObject(b []byte, fn func(key []byte, start, end int)) bool {
	i := skipSpace(b, 0)
	if i >= len(b) || b[i] != '{' {
		return false
	}
	i++
	for {
		i = skipSpace(b, i)
		if i >= len(b) || b[i] == '}' {
			return true
		}
		if b[i] == ',' {
			i++
			continue
		}
		start := i
		keyEnd := skipString(b, i)
		key := b[i+1 : keyEnd-1]
		i = skipSpace(b, keyEnd)
		if i >= len(b) || b[i] != ':' {
			return false
		}
		i = skipSpace(b, i+1)
		i = skipValue(b, i)
		fn(key, start, i)
	}
}

func skipSpace(b []byte, i int) int {
	for i < len(b) && (b[i] == ' ' || b[i] == '\t' || b[i] == '\n' || b[i] == '\r') {
		i++
	}
	return i
}

// skipString returns the index after the string that starts at b[i].
func skipString(b []byte, i int) int {
	i++ // opening quote
	for i < len(b) {
		switch b[i] {
		case '\\':
			i += 2
		case '"':
			return i + 1
		default:
			i++
		}
	}
	return len(b)
}

// skipValue returns the index after the JSON value that starts at b[i].
func skipValue(b []byte, i int) int {
	if i >= len(b) {
		return i
	}
	switch b[i] {
	case '"':
		return skipString(b, i)
	case '{', '[':
		depth := 0
		for i < len(b) {
			switch b[i] {
			case '"':
				i = skipString(b, i)
				continue
			case '{', '[':
				depth++
			case '}', ']':
				depth--
				if depth == 0 {
					return i + 1
				}
			}
			i++
		}
		return i
	}
	for i < len(b) {
		switch b[i] {
		case ',', '}', ']', ' ', '\t', '\n', '\r':
			return i
		}
		i++
	}
	return i
}
