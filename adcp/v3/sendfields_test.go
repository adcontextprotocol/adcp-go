package adcp

import (
	"bytes"
	"encoding/json"
	"errors"
	"fmt"
	"strings"
	"sync"
	"testing"

	"github.com/stretchr/testify/assert"
	"github.com/stretchr/testify/require"
)

// sendFixture carries both lists the way a generated struct does. Count is on
// both lists, to test the order between them.
type sendFixture struct {
	Name            string       `json:"name,omitempty"`
	Cap             *float64     `json:"cap,omitempty"`
	Any             any          `json:"any,omitempty"`
	Tags            []string     `json:"tags,omitempty"`
	Flag            bool         `json:"flag,omitempty"`
	Count           int          `json:"count,omitempty"`
	Always          string       `json:"always"`
	Skipped         string       `json:"-"`
	Inner           *sendFixture `json:"inner,omitempty"`
	ForceSendFields []string     `json:"-" adcp:"Flag,Count"`
	NullFields      []string     `json:"-" adcp:"Cap,Any,Tags,Count"`
}

func (s sendFixture) MarshalJSON() ([]byte, error) {
	type noMethod sendFixture
	return marshalSendFields[sendFixture](noMethod(s))
}

// plainFixture is sendFixture as it was before the lists: same fields and tags,
// no lists, no methods.
type plainFixture struct {
	Name    string        `json:"name,omitempty"`
	Cap     *float64      `json:"cap,omitempty"`
	Any     any           `json:"any,omitempty"`
	Tags    []string      `json:"tags,omitempty"`
	Flag    bool          `json:"flag,omitempty"`
	Count   int           `json:"count,omitempty"`
	Always  string        `json:"always"`
	Skipped string        `json:"-"`
	Inner   *plainFixture `json:"inner,omitempty"`
}

func f64(v float64) *float64 { return &v }

func mustMarshal(t *testing.T, v any) string {
	t.Helper()
	b, err := json.Marshal(v)
	require.NoError(t, err)
	return string(b)
}

func TestSendFieldsEmptyListsEncodeByteForByteAsBefore(t *testing.T) {
	cases := map[string]struct {
		s sendFixture
		p plainFixture
	}{
		"zero": {sendFixture{}, plainFixture{}},
		"values": {
			sendFixture{Name: "a", Cap: f64(0), Any: map[string]any{"b": []int{1}}, Tags: []string{}, Flag: true, Count: 3, Always: "x"},
			plainFixture{Name: "a", Cap: f64(0), Any: map[string]any{"b": []int{1}}, Tags: []string{}, Flag: true, Count: 3, Always: "x"},
		},
		"html and unicode": {
			sendFixture{Name: "<a href=\"x\">&</a>   é", Always: "\xff"},
			plainFixture{Name: "<a href=\"x\">&</a>   é", Always: "\xff"},
		},
		"nested": {
			sendFixture{Inner: &sendFixture{Cap: f64(1.5)}},
			plainFixture{Inner: &plainFixture{Cap: f64(1.5)}},
		},
		"empty lists, not nil": {
			sendFixture{ForceSendFields: []string{}, NullFields: []string{}, Count: 1},
			plainFixture{Count: 1},
		},
	}
	for name, tc := range cases {
		t.Run(name, func(t *testing.T) {
			// Marshal, a value in a slice and a map, MarshalIndent and an encoder
			// with HTML escaping off: each is what the plain struct gives.
			assert.Equal(t, mustMarshal(t, tc.p), mustMarshal(t, tc.s))
			assert.Equal(t, mustMarshal(t, &tc.p), mustMarshal(t, &tc.s))
			assert.Equal(t, mustMarshal(t, []plainFixture{tc.p}), mustMarshal(t, []sendFixture{tc.s}))
			assert.Equal(t, mustMarshal(t, map[string]plainFixture{"k": tc.p}), mustMarshal(t, map[string]sendFixture{"k": tc.s}))

			want, err := json.MarshalIndent(tc.p, ">", "  ")
			require.NoError(t, err)
			got, err := json.MarshalIndent(tc.s, ">", "  ")
			require.NoError(t, err)
			assert.Equal(t, string(want), string(got))

			encode := func(v any) string {
				var buf bytes.Buffer
				enc := json.NewEncoder(&buf)
				enc.SetEscapeHTML(false)
				require.NoError(t, enc.Encode(v))
				return buf.String()
			}
			assert.Equal(t, encode(tc.p), encode(tc.s))
		})
	}
}

func TestSendFieldsNullAndForceAreSentInFieldOrder(t *testing.T) {
	s := sendFixture{
		Name: "n", Always: "x", Inner: &sendFixture{},
		NullFields:      []string{"Tags", "Cap", "Any"},
		ForceSendFields: []string{"Count", "Flag"},
	}
	assert.Equal(t, `{"name":"n","cap":null,"any":null,"tags":null,"flag":false,"count":0,"always":"x","inner":{"always":""}}`, mustMarshal(t, s))

	// A forced field that holds a value is sent once, with its value.
	s = sendFixture{Flag: true, Count: 2, ForceSendFields: []string{"Flag", "Count", "Flag"}}
	assert.Equal(t, `{"flag":true,"count":2,"always":""}`, mustMarshal(t, s))

	// The lists apply at every level, and to a value that is not addressable.
	s = sendFixture{Inner: &sendFixture{NullFields: []string{"Cap"}}, ForceSendFields: []string{"Flag"}}
	assert.Equal(t, `{"flag":false,"always":"","inner":{"cap":null,"always":""}}`, mustMarshal(t, s))
	assert.Equal(t, `[{"cap":null,"always":""}]`, mustMarshal(t, []sendFixture{{NullFields: []string{"Cap"}}}))
	assert.Equal(t, `{"k":{"cap":null,"always":""}}`, mustMarshal(t, map[string]sendFixture{"k": {NullFields: []string{"Cap"}}}))
	assert.Equal(t, `{"cap":null,"always":""}`, mustMarshal(t, &sendFixture{NullFields: []string{"Cap"}}))

	// A name on both lists is sent as null while the field is empty.
	assert.Equal(t, `{"count":null,"always":""}`, mustMarshal(t, sendFixture{NullFields: []string{"Count"}, ForceSendFields: []string{"Count"}}))
	// The null replaces a key that is already there.
	assert.Equal(t, `{"count":null,"always":""}`, mustMarshal(t, sendFixture{Count: 0, NullFields: []string{"Count"}}))
}

func TestSendFieldsRefuseEntriesThatCannotBeSent(t *testing.T) {
	for name, tc := range map[string]struct {
		s    sendFixture
		want string
	}{
		"unknown null name":        {sendFixture{NullFields: []string{"Cpa"}}, `NullFields: "Cpa" is not a field of sendFixture`},
		"unknown force name":       {sendFixture{ForceSendFields: []string{"Fag"}}, `ForceSendFields: "Fag" is not a field of sendFixture`},
		"json name, not Go name":   {sendFixture{NullFields: []string{"cap"}}, `"cap" is not a field`},
		"map entry syntax":         {sendFixture{NullFields: []string{"Any.key"}}, `"Any.key" is not a field`},
		"field the tag omits":      {sendFixture{NullFields: []string{"Name"}}, "sendFixture.Name does not accept null"},
		"required field":           {sendFixture{NullFields: []string{"Always"}}, "sendFixture.Always does not accept null"},
		"field that is not json":   {sendFixture{NullFields: []string{"Skipped"}}, `"Skipped" is not a field`},
		"a list is not a field":    {sendFixture{NullFields: []string{"NullFields"}}, `"NullFields" is not a field`},
		"force a field not listed": {sendFixture{ForceSendFields: []string{"Name"}}, "sendFixture.Name cannot be force-sent"},
		"null with a pointer":      {sendFixture{Cap: f64(0), NullFields: []string{"Cap"}}, "sendFixture.Cap has a value"},
		"null with a value in any": {sendFixture{Any: map[string]any{"a": 1}, NullFields: []string{"Any"}}, "sendFixture.Any has a value"},
		"null with a non-nil slice": {
			sendFixture{Tags: []string{"a"}, NullFields: []string{"Tags"}}, "sendFixture.Tags has a value",
		},
		"nested entry": {sendFixture{Inner: &sendFixture{NullFields: []string{"Nope"}}}, `"Nope" is not a field`},
	} {
		t.Run(name, func(t *testing.T) {
			_, err := json.Marshal(tc.s)
			require.Error(t, err)
			assert.ErrorIs(t, err, ErrInvalidSendField)
			assert.Contains(t, err.Error(), tc.want)

			// A struct value, a pointer and a slice element all refuse.
			_, err = json.Marshal(&tc.s)
			assert.ErrorIs(t, err, ErrInvalidSendField)
			_, err = json.Marshal([]sendFixture{tc.s})
			assert.ErrorIs(t, err, ErrInvalidSendField)
		})
	}

	// An entry in a list that is empty of values is not an error when the
	// field is empty, and one name twice is the same name.
	assert.Equal(t, `{"cap":null,"always":""}`, mustMarshal(t, sendFixture{NullFields: []string{"Cap", "Cap"}}))
}

// A field that holds ClearField() (a typed nil pointer in an `any`) already
// encodes as null, so naming it in NullFields is the same request, not an error.
func TestSendFieldsAcceptClearFieldOnANullField(t *testing.T) {
	assert.Equal(t, `{"any":null,"always":""}`, mustMarshal(t, sendFixture{Any: ClearField(), NullFields: []string{"Any"}}))
	assert.Equal(t, `{"any":null,"always":""}`, mustMarshal(t, sendFixture{Any: ClearField()}))
	assert.Equal(t, `{"any":null,"always":""}`, mustMarshal(t, sendFixture{Any: (*int)(nil), NullFields: []string{"Any"}}))
	// A typed nil map or slice encodes as null too.
	assert.Equal(t, `{"any":null,"always":""}`, mustMarshal(t, sendFixture{Any: map[string]int(nil), NullFields: []string{"Any"}}))
	assert.Equal(t, `{"any":null,"always":""}`, mustMarshal(t, sendFixture{Any: []int(nil), NullFields: []string{"Any"}}))
	// An empty but non-nil map or slice is a value.
	_, err0 := json.Marshal(sendFixture{Any: []int{}, NullFields: []string{"Any"}})
	assert.ErrorIs(t, err0, ErrInvalidSendField)
	// A non-nil pointer is a value.
	one := 1
	_, err := json.Marshal(sendFixture{Any: &one, NullFields: []string{"Any"}})
	assert.ErrorIs(t, err, ErrInvalidSendField)
}

// The lists are for sending. A type that carries them decodes exactly as the
// same struct without them: nothing fills a list, and a caller's decoder
// options still apply inside it.
func TestSendFieldsDecodeAsThePlainStructDoes(t *testing.T) {
	// Null, false and zero leave both lists empty, and the values are what the
	// plain struct decodes to.
	for _, wire := range []string{
		`{}`,
		`{"cap":null,"any":null,"tags":null,"flag":false,"count":0,"always":"x"}`,
		`{"cap":0,"flag":true,"count":2,"tags":[],"inner":{"cap":null,"flag":false}}`,
		`{"c\u0061p":null,"CAP":null}`,
		`{"unknown":null}`,
	} {
		var s sendFixture
		var p plainFixture
		require.NoError(t, json.Unmarshal([]byte(wire), &s), wire)
		require.NoError(t, json.Unmarshal([]byte(wire), &p), wire)
		assert.Nil(t, s.NullFields, wire)
		assert.Nil(t, s.ForceSendFields, wire)
		assert.Equal(t, mustMarshal(t, p), mustMarshal(t, s), wire)
		if s.Inner != nil {
			assert.Nil(t, s.Inner.NullFields, wire)
			assert.Nil(t, s.Inner.ForceSendFields, wire)
		}
	}

	// A decoded value is DeepEqual to the literal, which has no lists.
	var s sendFixture
	require.NoError(t, json.Unmarshal([]byte(`{"flag":false,"cap":null,"always":"x"}`), &s))
	assert.Equal(t, sendFixture{Always: "x"}, s)

	// Decoding into a reused struct leaves its lists as they were, and sets none.
	s = sendFixture{NullFields: []string{"Cap"}, ForceSendFields: []string{"Flag"}}
	require.NoError(t, json.Unmarshal([]byte(`{"cap":null,"flag":false}`), &s))
	assert.Equal(t, []string{"Cap"}, s.NullFields)
	assert.Equal(t, []string{"Flag"}, s.ForceSendFields)
	s = sendFixture{}
	require.NoError(t, json.Unmarshal([]byte(`{"cap":null,"flag":false}`), &s))
	require.NoError(t, json.Unmarshal([]byte(`{"count":0,"any":null}`), &s))
	assert.Nil(t, s.NullFields)
	assert.Nil(t, s.ForceSendFields)

	// null for a field that is not a pointer is a no-op in encoding/json, and
	// the field keeps its value.
	s = sendFixture{Count: 4}
	require.NoError(t, json.Unmarshal([]byte(`{"count":null}`), &s))
	assert.Equal(t, 4, s.Count)

	// A decoder's options reach the nested value and the any field.
	dec := json.NewDecoder(strings.NewReader(`{"inner":{"unknown":1}}`))
	dec.DisallowUnknownFields()
	assert.Error(t, dec.Decode(new(sendFixture)))
	dec = json.NewDecoder(strings.NewReader(`{"any":12345678901234567890}`))
	dec.UseNumber()
	s = sendFixture{}
	require.NoError(t, dec.Decode(&s))
	assert.Equal(t, json.Number("12345678901234567890"), s.Any)

	// Errors are encoding/json's own, naming the type as for the plain struct.
	var plainErr, sendErr *json.UnmarshalTypeError
	require.ErrorAs(t, json.Unmarshal([]byte(`{"cap":"x"}`), new(plainFixture)), &plainErr)
	require.ErrorAs(t, json.Unmarshal([]byte(`{"cap":"x"}`), new(sendFixture)), &sendErr)
	assert.Equal(t, plainErr.Value, sendErr.Value)
	assert.Equal(t, plainErr.Field, sendErr.Field)
	assert.Equal(t, plainErr.Offset, sendErr.Offset)
	assert.Equal(t, "sendFixture", sendErr.Struct)
}

func TestSendFieldsEmbeddingPromotesTheMethods(t *testing.T) {
	// This is why the docs say to use a named field: the embedded struct's
	// MarshalJSON is promoted and the outer struct's own fields are lost.
	type embeds struct {
		sendFixture
		Extra string `json:"extra"`
	}
	assert.Equal(t, `{"always":""}`, mustMarshal(t, embeds{Extra: "lost"}))
	// A non-nil embedded pointer promotes the same way; a nil one panics, where
	// it used to be omitted.
	type embedsPtr struct {
		*sendFixture
		Extra string `json:"extra"`
	}
	assert.Equal(t, `{"always":""}`, mustMarshal(t, embedsPtr{sendFixture: &sendFixture{}, Extra: "lost"}))
	assert.Panics(t, func() { _, _ = json.Marshal(embedsPtr{Extra: "x"}) })
	type names struct {
		Fixture sendFixture `json:"fixture"`
		Extra   string      `json:"extra"`
	}
	assert.Equal(t, `{"fixture":{"always":""},"extra":"kept"}`, mustMarshal(t, names{Extra: "kept"}))

	// A type that embeds in the type with the lists is refused when it is
	// encoded, instead of being mistaken for one.
	type badOuter struct {
		sendFixture
		ForceSendFields []string `json:"-" adcp:"Extra"`
		Extra           bool     `json:"extra,omitempty"`
	}
	_, err := marshalSendFields[badOuter](badOuter{})
	assert.ErrorContains(t, err, "embedded field sendFixture")
}

func TestSendFieldsBadDeclarationsFailWhenUsed(t *testing.T) {
	type unknownTag struct {
		A               bool     `json:"a,omitempty"`
		ForceSendFields []string `json:"-" adcp:"B"`
	}
	_, err := marshalSendFields[unknownTag](unknownTag{})
	assert.ErrorContains(t, err, `accepts "B", which is not a field`)

	type forceNonScalar struct {
		A               []string `json:"a,omitempty"`
		ForceSendFields []string `json:"-" adcp:"A"`
	}
	_, err = marshalSendFields[forceNonScalar](forceNonScalar{})
	assert.ErrorContains(t, err, "not a bool, number or string")

	type wrongListType struct {
		A          bool   `json:"a,omitempty"`
		NullFields string `json:"-"`
	}
	_, err = marshalSendFields[wrongListType](wrongListType{})
	assert.ErrorContains(t, err, "NullFields must be []string")

	// The same type reports the same error every time, from the cache.
	_, err = marshalSendFields[unknownTag](unknownTag{})
	assert.ErrorContains(t, err, `accepts "B"`)

	// A type without lists encodes as it is.
	type noLists struct {
		A bool `json:"a,omitempty"`
	}
	out, err := marshalSendFields[noLists](noLists{A: true})
	require.NoError(t, err)
	assert.Equal(t, `{"a":true}`, string(out))
}

func TestSendFieldsUnexportedAndRenamedFields(t *testing.T) {
	type renamed struct {
		Visible  *int   `json:"visible_name,omitempty"`
		Plain    *int   `json:",omitempty"`
		hidden   string // an unexported field is not on the wire
		Required string `json:"req"`
		// Without omitempty the key is always there; null replaces its value.
		Always          *int     `json:"always"`
		NullFields      []string `json:"-" adcp:"Visible,Plain,Always"`
		ForceSendFields []string `json:"-"`
	}
	_ = renamed{}.hidden
	out, err := marshalSendFields[renamed](renamed{Required: "r", NullFields: []string{"Plain", "Visible", "Always"}})
	require.NoError(t, err)
	assert.Equal(t, `{"visible_name":null,"Plain":null,"req":"r","always":null}`, string(out))
}

func TestSendFieldsConcurrentUse(t *testing.T) {
	var wg sync.WaitGroup
	for i := range 16 {
		wg.Add(1)
		go func() {
			defer wg.Done()
			s := sendFixture{NullFields: []string{"Cap"}, ForceSendFields: []string{"Flag"}, Name: fmt.Sprint(i)}
			b, err := json.Marshal(s)
			assert.NoError(t, err)
			assert.Contains(t, string(b), `"cap":null`)
		}()
	}
	wg.Wait()
}

func TestSendFieldsErrorIsNotLostThroughTheEncoder(t *testing.T) {
	// An error from the base encoding is returned as encoding/json gives it.
	_, err := json.Marshal(sendFixture{Any: make(chan int)})
	var unsupported *json.UnsupportedTypeError
	assert.ErrorAs(t, err, &unsupported)
	_, err = json.Marshal(plainFixture{Any: make(chan int)})
	assert.ErrorAs(t, err, &unsupported)

	var buf bytes.Buffer
	assert.True(t, errors.Is(json.NewEncoder(&buf).Encode(sendFixture{NullFields: []string{"X"}}), ErrInvalidSendField))
}

// Strings with quotes, backslashes, braces, a newline and "<" sit next to a
// non-empty list, so the encoded object is edited around them. Each must come
// back intact, with the null where it was asked for, in every encoder mode.
func TestSendFieldsKeepTrickyStringsIntact(t *testing.T) {
	for _, name := range []string{`a"b`, `a\b`, `}{","x":1`, `\\"`, "a\nb", "a<b>&", `"`, `\`} {
		for _, esc := range []bool{true, false} {
			v := sendFixture{Name: name, Always: name, Inner: &sendFixture{Name: name}, NullFields: []string{"Cap"}, ForceSendFields: []string{"Flag"}}
			var buf bytes.Buffer
			enc := json.NewEncoder(&buf)
			enc.SetEscapeHTML(esc)
			require.NoError(t, enc.Encode(v), "%q", name)
			var back map[string]json.RawMessage
			require.NoError(t, json.Unmarshal(buf.Bytes(), &back), "%q: %s", name, buf.String())
			var got string
			require.NoError(t, json.Unmarshal(back["name"], &got))
			assert.Equal(t, name, got)
			assert.JSONEq(t, `null`, string(back["cap"]), "%q", name)
			assert.JSONEq(t, `false`, string(back["flag"]), "%q", name)
			var inner sendFixture
			require.NoError(t, json.Unmarshal(back["inner"], &inner))
			assert.Equal(t, name, inner.Name)
		}
	}
}

// A field without omitempty is always in the output; a NullFields entry replaces
// its value with null.
func TestSendFieldsNullReplacesAKeyThatIsAlwaysThere(t *testing.T) {
	type always struct {
		A          string   `json:"a"`
		B          string   `json:"b,omitempty"`
		NullFields []string `json:"-" adcp:"A"`
	}
	out, err := marshalSendFields[always](always{A: "", B: "x", NullFields: []string{"A"}})
	require.NoError(t, err)
	assert.Equal(t, `{"a":null,"b":"x"}`, string(out))
}

// Empty values of every kind NullFields can name count as empty, a non-nil
// empty slice and map included.
func TestSendFieldsNullAcceptsEveryEmptyKind(t *testing.T) {
	type kinds struct {
		S          []string       `json:"s,omitempty"`
		M          map[string]int `json:"m,omitempty"`
		N          int            `json:"n,omitempty"`
		U          uint           `json:"u,omitempty"`
		F          float64        `json:"f,omitempty"`
		B          bool           `json:"b,omitempty"`
		T          string         `json:"t,omitempty"`
		P          *int           `json:"p,omitempty"`
		NullFields []string       `json:"-" adcp:"S,M,N,U,F,B,T,P"`
	}
	all := []string{"S", "M", "N", "U", "F", "B", "T", "P"}
	out, err := marshalSendFields[kinds](kinds{S: []string{}, M: map[string]int{}, NullFields: all})
	require.NoError(t, err)
	assert.Equal(t, `{"s":null,"m":null,"n":null,"u":null,"f":null,"b":null,"t":null,"p":null}`, string(out))
	for name, v := range map[string]kinds{
		"S": {S: []string{"a"}}, "M": {M: map[string]int{"a": 1}}, "N": {N: 1}, "U": {U: 1},
		"F": {F: 1}, "B": {B: true}, "T": {T: "x"}, "P": {P: new(int)},
	} {
		v.NullFields = []string{name}
		_, err := marshalSendFields[kinds](v)
		assert.ErrorIs(t, err, ErrInvalidSendField, name)
	}
}

// omitzero is recognised like omitempty: a forced zero value is sent.
func TestSendFieldsForceSendsAnOmitzeroField(t *testing.T) {
	type zero struct {
		Flag            bool     `json:"flag,omitzero"`
		ForceSendFields []string `json:"-" adcp:"Flag"`
	}
	out, err := marshalSendFields[zero](zero{ForceSendFields: []string{"Flag"}})
	require.NoError(t, err)
	assert.Equal(t, `{"flag":false}`, string(out))
	out, err = marshalSendFields[zero](zero{})
	require.NoError(t, err)
	assert.Equal(t, `{}`, string(out))
}
