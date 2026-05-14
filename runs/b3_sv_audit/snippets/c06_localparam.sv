module c06_localparam #(parameter int WIDTH = 8) (
    input  logic [WIDTH-1:0] a,
    output logic [WIDTH-1:0] y
);
    localparam logic [WIDTH-1:0] MASK = {WIDTH{1'b1}};
    assign y = a & MASK;
endmodule
