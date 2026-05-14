module c09_assert (
    input  logic       clk,
    input  logic [7:0] a,
    output logic [7:0] y
);
    assign y = a;
    always_ff @(posedge clk) begin
        assert (a !== 8'hxx);
    end
endmodule
